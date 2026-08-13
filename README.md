---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 4c692ed82e7bd92f9c2bdd20ed7ef71e_87ea6b7b96b811f1ac84525400f8a581
    ReservedCode1: 0QyCVwIS+OWHyqU3NowO48m4dsJfeRDs9M4C/Cqk/HBi4NesdDHNHAGddM1kga6BKjkJ1QRY27e30+fBqgFczoL6sAo0VXU/vKKFaXI4r2l84xmQFwQpe5wsmmHtcZk4JFoRA5CR5AXZKis10oqpusXXUlRdfR/zPvEESKsBZA8cdrSXRlCvJ+dVBrk=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 4c692ed82e7bd92f9c2bdd20ed7ef71e_87ea6b7b96b811f1ac84525400f8a581
    ReservedCode2: 0QyCVwIS+OWHyqU3NowO48m4dsJfeRDs9M4C/Cqk/HBi4NesdDHNHAGddM1kga6BKjkJ1QRY27e30+fBqgFczoL6sAo0VXU/vKKFaXI4r2l84xmQFwQpe5wsmmHtcZk4JFoRA5CR5AXZKis10oqpusXXUlRdfR/zPvEESKsBZA8cdrSXRlCvJ+dVBrk=
---

# wx-channels-download

微信视频号无水印下载服务：粘贴视频号分享链接，自动解析并下载视频。支持批量下载、断点续传、进度条，并提供 HTTP API 方便集成到其他程序。

> 解析基于腾讯元宝的网页接口，需要你自己的元宝登录 Cookie。本项目仅供技术交流与学习，请遵守法律法规与平台服务条款。

## 功能特性

- 粘贴整段分享文案，自动提取其中的视频号链接
- 解析出视频标题、作者、封面、无水印视频地址
- 单视频下载 + 断点续传 + 实时进度条（速度 / 大小）
- 批量下载 + 异步并发 + 整体进度条
- 流式转发接口，边下边传，适合前端直接播放或下载
- RESTful API，多账号 Cookie 轮换，降低单账号风控

## 快速开始

### 1. 环境要求

- Python 3.10+
- 一个能登录腾讯元宝的账号

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置 Cookie

1. 浏览器打开并登录 <https://yuanbao.tencent.com/>
2. 按 F12 打开开发者工具，切到 Network（网络）标签
3. 在页面上随便发一条消息，找到任意一个发往 `yuanbao.tencent.com` 的请求
4. 在请求头里复制完整的 `Cookie` 值
5. 复制 `.env.example` 为 `.env`，把 Cookie 填到 `SPH_COOKIE`

```bash
cp .env.example .env
```

编辑 `.env`：

```
SPH_COOKIE=你复制到的cookie字符串
```

多个账号的 Cookie 用英文逗号分隔，解析时会自动轮换。

### 4. 启动服务

```bash
python -m app.main
```

默认监听 `0.0.0.0:8000`，浏览器打开 <http://localhost:8000/health> 验证是否配置成功。

## API 文档

启动后访问 <http://localhost:8000/docs> 查看交互式文档。

### POST /parse

解析视频号链接，返回视频信息。

```json
{"url": "https://weixin.qq.com/sph/Axv548mzBF"}
```

响应：

```json
{
  "success": true,
  "message": "ok",
  "data": {
    "title": "视频标题",
    "author": "作者昵称",
    "cover_url": "https://...",
    "video_url": "https://...",
    "ext": "mp4"
  }
}
```

### POST /download

下载视频到服务端磁盘并返回文件。

```json
{"url": "https://weixin.qq.com/sph/Axv548mzBF"}
```

### POST /download/stream

流式转发视频（边下边传，不落盘），适合前端集成。

```json
{"url": "https://weixin.qq.com/sph/Axv548mzBF"}
```

### POST /download/batch

批量下载，返回每个链接的结果。

```json
{"urls": ["https://weixin.qq.com/sph/xxx", "https://weixin.qq.com/sph/yyy"]}
```

## 技术原理

微信视频号的视频地址经过加密、动态生成，不会直接出现在网页源码里。本项目采用「腾讯元宝两步解析」方案：

1. 调用元宝的 `get_parse_result` 接口，把视频号链接转换成 `wx_export_id` + `playable_url`
2. 用得到的 `token` / `eid` 调用视频号的 `get_feed_info` 接口，取出真实视频地址

下载时携带 `Referer` 防盗链头，由服务端代理转发，规避 CDN 的 403 校验。

## 已知限制

- **清晰度**：元宝/视频号接口主要返回默认质量，多清晰度选择能力受限，当前默认取可用质量。
- **接口稳定性**：解析依赖元宝接口，接口字段或 Cookie 失效时需按上方步骤重新获取 Cookie 或小幅调整解析逻辑。

## 项目结构

```
wx-channels-download/
├── app/
│   ├── main.py        # FastAPI 路由
│   ├── parser.py      # 元宝两步解析
│   ├── downloader.py  # 下载器（断点续传/进度条/并发/流式）
│   ├── schemas.py     # 请求响应模型
│   └── config.py      # 配置加载
├── .env.example
├── requirements.txt
└── LICENSE
```

## 免责声明

本项目仅供技术交流与学习研究，请遵守法律法规与平台服务条款，勿用于任何非法用途。下载或使用即视为你知晓并同意，由此产生的一切后果由使用者自行承担。

## 致谢

解析思路参考以下开源项目：

- [xingchen-video-download](https://github.com/xingchenyd/xingchen-video-download)
- [wx_channels_download](https://github.com/ltaoo/wx_channels_download)
*（内容由AI生成，仅供参考）*
