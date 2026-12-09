# Remotion 渲染器(实验中)

路线 B 第一步:用代码模板把每段口播渲染成动画画面,和现有 FFmpeg 成片对比。
不接入现有流水线,不改数据库。

## 用法

```bash
cd renderer
npm install

# 1. 从现有项目导出分镜表(只读数据库)
python3 scripts/export_props.py <project_id> samples/radiation-scenes.json > out/props.json

# 2. 可视化预览 / 调试(浏览器打开 Remotion Studio)
npx remotion studio --props=out/props.json --public-dir ../backend/data

# 3. 渲染成片
npx remotion render Episode out/remotion_16x9.mp4 --props=out/props.json --public-dir ../backend/data
```

## 画面模板(`src/scenes/`)

| type | 效果 |
|---|---|
| `title` | 片头/结尾标题卡 |
| `compare` | 左右两个大数字对比,数字滚动 |
| `bars` | 柱状图依次长高 |
| `stat` | 圆环百分比,可带一个对照数字 |
| `bullets` | 要点逐条滑入,当前条高亮 |
| `slide` | 原图片 + 运镜(推拉摇移) |

所有模板下方叠加逐字高亮字幕。元素的出场时机可以用 `cue` 绑定到口播里的某几个字。
