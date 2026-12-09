"""AI 分镜规划:读每段口播稿,为每段挑一个动画模板并填好内容。

只用口播里出现过的数字和说法,不编造;拿不准的段落保留原配图。
"""

from __future__ import annotations

import json
import logging
import re

from sqlalchemy import select

from ..database import async_session_factory
from ..models import Project, Segment
from ..providers.base import ProviderType
from ..providers.registry import ProviderRegistry
from ..providers.text.base import TextGenerationRequest
from .remotion_service import SCENE_TYPES
from .usage_service import record_text_usage

logger = logging.getLogger(__name__)

SYSTEM = """你是科普短视频的分镜师。视频由很多段口播组成,每段配一个画面。
你的任务:为每段选择最合适的动画模板,并填好模板内容,让观众一眼看懂这段在讲什么。

可用模板(type)与字段:
1. "title" 标题卡: {"type":"title","kicker":"小标(可选,≤8字)","title":"大标题(≤16字)","subtitle":"副标题(可选,≤24字)"}
   适合:开场、章节转折、最后的总结金句。
2. "compare" 左右大数字对比: {"type":"compare","kicker":"","heading":"一句话标题(≤16字)",
   "left":{"label":"","value":数字,"decimals":小数位,"unit":"单位","color":"#2BAE66"},
   "right":{"label":"","value":数字,"decimals":小数位,"unit":"单位","color":"#C8412E"},
   "cue":"右边出场时机","footnote":"一句补充(可选)"}
   适合:两个数字的强烈对比。绿色表示低/安全,红色表示高/风险。
3. "bars" 柱状图: {"type":"bars","kicker":"","heading":"","unit":"统一单位","decimals":小数位,
   "items":[{"label":"≤6字","value":数字,"cue":"出场时机"}],"highlight":要强调的序号(可选),"footnote":"(可选)"}
   适合:2~5 个同单位数字的比较。
4. "stat" 关键数字: {"type":"stat","kicker":"","heading":"","value":数字,"decimals":0,"suffix":"%或单位","caption":"这个数字的含义(≤12字)",
   "versus":{"value":数字,"suffix":"","caption":"","cue":"出场时机"}(可选)}
   适合:一个或两个关键百分比/倍数。suffix 为 "%" 时会画圆环。
5. "bullets" 要点逐条出现: {"type":"bullets","kicker":"","heading":"","items":[{"text":"≤18字","cue":"出场时机"}]}
   适合:步骤、建议、几个并列要点(2~4 条)。
6. "diagram" AI 插画图解: {"type":"diagram","kicker":"","heading":"一句话标题(≤16字)",
   "art_prompt":"底图插画的画面描述(中文,40~120字)",
   "marks":[{"kind":"point|arrow|flow|zoom","target":"图中某个结构","from_target":"起点结构(arrow/flow 必填)","text":"标签(≤10字,zoom 不需要)","cue":"出场时机"}]}
   适合:需要"看到"才更容易懂的段落——
     a) 机制和过程:生理、病理、药物作用、物理/天文原理等"怎么发生的";
     b) 身体部位和结构:讲到某个器官、骨骼、组织,或某个部位受到影响(例如"骨髓剂量""拍的是手掌和手腕");
     c) 检查和操作场景:某种检查/治疗是怎么做的、照的是哪里(例如"孩子做头颅 CT""拍胸片")。
   段落里有数字时也可以用:把关键数字写进标签,比如 {"kind":"point","target":"骨髓","text":"骨髓 9.8 毫戈瑞"}。
   - art_prompt 描述一张医学/科学插画:画什么结构、什么视角、各结构的相对位置。画面里必须能看见 marks 里提到的每个 target。
     不要写风格词和"文字/标签",系统会统一加。
   - marks 2~4 个,按口播顺序排列:
     point=在 target 上画圈并标注;arrow=从 from_target 指向 target 的箭头(表示作用、推动、变化方向);
     flow=从 from_target 流向 target 的粒子流(表示激素/血液/信号/物质的运输);zoom=镜头推近 target(一段最多一个)。
   - target 写成看图能找到的具体结构名,比如"垂体""骨骺生长板""肝脏""肺泡",不要写抽象概念。
   - 只用于能真实画出来的东西(器官、骨骼、细胞、血管、神经、检查设备和场景、天体……)。
     抽象的推理、观点、建议、纯统计比较不要用 diagram,改用 bullets、bars 或 title。
   - 数量要求:每期必须有 2~4 段 diagram(全片少于 8 段时 1~2 段),不能一段都没有。
     从上面 a/b/c 三类里挑最需要看图的段落;同一个部位或结构不要连续画两次。
7. null:保留这一段原来的配图(加运镜)。适合:描述性内容、没有明显结构的段落,或需要看图的段落。

硬性规则:
- 每个 value 都必须是这段口播原文里明确念出来的数字,绝不编造,不换算,不用 0 代表"没关联/不显著"。
  原文只有一个数字时用 stat(不带 versus)或 bullets,不要硬凑对比。
- 柱状图里的数字必须是同一种单位、可以直接比大小的量;单位或量级不同就改用 bullets。
- versus 只在原文有两个可以直接对照的同类数字时使用。
- cue 必须是从这段口播原文里原样复制的连续 2~6 个字,表示口播念到这里时该元素出场。
- 文字精炼,用观众听得懂的说法;kicker 是很短的小标签。
- 大约一半到三分之二的段落用动画模板,其余保留配图(null),画面才有节奏。相邻两段尽量不要用同一种模板。
- 只输出 JSON,格式:{"scenes":[{"index":段落序号,"scene":{...}或null}, ...]},每段都要有。"""


def _clean_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("AI 没有返回 JSON")
    return json.loads(m.group(0))


_CN_DIGIT = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNIT = {"十": 10, "百": 100, "千": 1000}


def _cn_int(s: str) -> int:
    total, section, digit = 0, 0, 0
    for ch in s:
        if ch in _CN_DIGIT:
            digit = _CN_DIGIT[ch]
        elif ch in _CN_UNIT:
            section += (digit or 1) * _CN_UNIT[ch]
            digit = 0
        elif ch == "万":
            total += (section + digit) * 10000
            section, digit = 0, 0
    return total + section + digit


def extract_numbers(text: str) -> set[float]:
    """找出口播里念到的所有数字(阿拉伯数字和中文数字都算),用来核对 AI 有没有编数"""
    nums: set[float] = set()
    for m in re.finditer(r"\d+(?:\.\d+)?", text):
        nums.add(float(m.group(0)))
    for m in re.finditer(r"[零〇一二两三四五六七八九十百千万]+(?:点[零〇一二三四五六七八九]+)?", text):
        tok = m.group(0)
        whole, _, frac = tok.partition("点")
        try:
            v = float(_cn_int(whole)) if whole else 0.0
            if frac:
                v += float("0." + "".join(str(_CN_DIGIT[c]) for c in frac))
            nums.add(v)
            # 年份等逐位念法:二零二六
            if all(c in _CN_DIGIT for c in whole) and len(whole) > 1:
                nums.add(float("".join(str(_CN_DIGIT[c]) for c in whole)))
        except (KeyError, ValueError):
            continue
    return nums


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def validate_scene(scene: dict | None, text: str) -> dict | None:
    """校验并清理 AI 给的分镜;不合格就返回 None(保留配图)"""
    if not isinstance(scene, dict) or scene.get("type") not in SCENE_TYPES or scene["type"] == "slide":
        return None
    t = scene["type"]
    said = extract_numbers(text)

    def said_ok(v: float | None) -> bool:
        return v is not None and any(abs(v - x) < 1e-6 for x in said)

    def fix_cue(obj: dict) -> None:
        cue = obj.get("cue")
        if cue and cue not in text:
            obj.pop("cue", None)

    fix_cue(scene)
    if t == "title":
        return scene if scene.get("title") else None
    if t == "compare":
        for side in ("left", "right"):
            s = scene.get(side)
            if not isinstance(s, dict) or not said_ok(_num(s.get("value"))):
                return None
            s["value"] = _num(s["value"])
        return scene
    if t == "bars":
        items = [i for i in scene.get("items") or [] if isinstance(i, dict) and said_ok(_num(i.get("value")))]
        if len(items) < 2:
            return None
        for i in items:
            i["value"] = _num(i["value"])
            fix_cue(i)
        scene["items"] = items[:6]
        return scene
    if t == "stat":
        if not said_ok(_num(scene.get("value"))):
            return None
        scene["value"] = _num(scene["value"])
        vs = scene.get("versus")
        if isinstance(vs, dict) and said_ok(_num(vs.get("value"))):
            vs["value"] = _num(vs["value"])
            fix_cue(vs)
        else:
            scene.pop("versus", None)
        return scene
    if t == "diagram":
        if not scene.get("heading") or not (scene.get("art_prompt") or scene.get("art")):
            return None
        marks = []
        zoomed = False
        for m in scene.get("marks") or []:
            if not isinstance(m, dict) or m.get("kind") not in ("point", "arrow", "flow", "zoom"):
                continue
            if not (m.get("target") or m.get("at")):
                continue
            if m["kind"] in ("arrow", "flow") and not (m.get("from_target") or m.get("from")):
                continue
            if m["kind"] == "zoom":
                if zoomed:
                    continue
                zoomed = True
            # 标签里的数字也必须是口播念过的,否则只保留圈注不写字
            label = str(m.get("text") or "")
            if any(not said_ok(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", label)):
                m.pop("text", None)
            fix_cue(m)
            marks.append(m)
        scene["marks"] = marks[:5]
        return scene
    if t == "bullets":
        items = [i for i in scene.get("items") or [] if isinstance(i, dict) and i.get("text")]
        if not items:
            return None
        for i in items:
            fix_cue(i)
        scene["items"] = items[:5]
        return scene
    return None


async def plan_scenes(project_id: str, overwrite: bool = False) -> dict:
    """为项目的所有段落规划分镜。overwrite=False 时不动已有分镜的段落。"""
    from .script_service import ScriptService

    async with async_session_factory() as db:
        project = await db.get(Project, project_id)
        if not project:
            raise ValueError("项目不存在")
        segs = list((await db.execute(
            select(Segment).where(Segment.project_id == project_id).order_by(Segment.segment_order)
        )).scalars().all())
        if not segs:
            raise ValueError("项目还没有段落")

        cfg = await ScriptService()._get_provider(db, "text")
        if not cfg:
            raise ValueError("没有可用的文本模型")
        provider = ProviderRegistry.instantiate(
            provider_type=ProviderType.TEXT, key=cfg.provider_key, api_key=cfg.api_key or "",
            api_base_url=cfg.api_base_url or "", model_id=cfg.model_id or "",
            config=json.loads(cfg.config_json) if cfg.config_json else None,
        )

        texts = [s.script_text or s.content or "" for s in segs]
        listing = "\n".join(f"[{i}] {t}" for i, t in enumerate(texts))
        prompt = f"视频主题:{project.title}\n\n以下是全部 {len(segs)} 段口播稿,请为每段规划画面:\n\n{listing}"
        resp = await provider.generate(TextGenerationRequest(
            prompt=prompt, system_prompt=SYSTEM, max_tokens=8000, temperature=0.4,
        ))
        await record_text_usage(
            project_id=project_id, provider_key=cfg.provider_key,
            model_id=resp.model_used or (cfg.model_id or ""), label="分镜规划",
            token_usage={"input_tokens": resp.token_usage.get("input", 0), "output_tokens": resp.token_usage.get("output", 0)},
        )
        data = _clean_json(resp.content)

        planned = {int(x["index"]): x.get("scene") for x in data.get("scenes", []) if "index" in x}
        changed = animated = 0
        for i, seg in enumerate(segs):
            if seg.scene_json and not overwrite:
                continue
            scene = validate_scene(planned.get(i), texts[i])
            seg.scene_json = json.dumps(scene, ensure_ascii=False) if scene else None
            changed += 1
            animated += 1 if scene else 0
        await db.commit()
        return {"segments": len(segs), "changed": changed, "animated": animated}


ILLUSTRATE = """把下面这段口播做成一个 "diagram"(AI 插画图解)分镜。
要求同上面 diagram 的说明:art_prompt 描述一张能看懂这段内容的插画,marks 2~4 个,target 必须是图里画得出来的具体结构或物体,
标签里的数字必须是口播原文念到的。只输出 JSON:{"scene":{...}}"""


async def illustrate_segment(project_id: str, segment_id: str) -> dict:
    """让 AI 把指定段落改成插画图解,并生成插画"""
    from .scene_art_service import make_art
    from .script_service import ScriptService

    async with async_session_factory() as db:
        project = await db.get(Project, project_id)
        seg = await db.get(Segment, segment_id)
        if not project or not seg or seg.project_id != project_id:
            raise ValueError("段落不存在")
        text = seg.script_text or seg.content or ""
        cfg = await ScriptService()._get_provider(db, "text")
        if not cfg:
            raise ValueError("没有可用的文本模型")
        provider = ProviderRegistry.instantiate(
            provider_type=ProviderType.TEXT, key=cfg.provider_key, api_key=cfg.api_key or "",
            api_base_url=cfg.api_base_url or "", model_id=cfg.model_id or "",
            config=json.loads(cfg.config_json) if cfg.config_json else None,
        )
        resp = await provider.generate(TextGenerationRequest(
            prompt=f"视频主题:{project.title}\n\n{ILLUSTRATE}\n\n口播:{text}",
            system_prompt=SYSTEM, max_tokens=1500, temperature=0.4,
        ))
        await record_text_usage(
            project_id=project_id, provider_key=cfg.provider_key,
            model_id=resp.model_used or (cfg.model_id or ""), label="插画分镜",
            token_usage={"input_tokens": resp.token_usage.get("input", 0), "output_tokens": resp.token_usage.get("output", 0)},
        )
        data = _clean_json(resp.content)
        raw = data.get("scene", data)
        if isinstance(raw, dict):
            raw["type"] = "diagram"
        scene = validate_scene(raw, text)
        if not scene:
            raise ValueError("AI 没能为这一段设计出插画,可以手动填写插画描述")
        seg.scene_json = json.dumps(scene, ensure_ascii=False)
        await db.commit()
    return await make_art(project_id, segment_id)
