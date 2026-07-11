# 小宇宙 (xiaoyuzhou.fm) RSS Spike

**日期：** 2026-07-10  
**测试者：** Plan 4 执行 agent  
**环境：** macOS Darwin 25.5.0，沙箱网络

## 目标

确认小宇宙 (xiaoyuzhou.fm) 是否提供公开 RSS feed，以决定 `XiaoyuzhouSource` adapter 的实现方式（继承 RSSSource 复用解析逻辑，或继承 SourceAdapter 抛 unsupported 错误）。

## 测试链接

- 样例 podcast 页面：`https://www.xiaoyuzhou.fm/podcast/61dRSOXVkO`
- 可能的 RSS 端点：`https://feeds.xiaoyuzhou.fm/podcast/61dRSOXVkO`

## 方法与结果

### 1. DNS 解析

```
dig xiaoyuzhou.fm A +short     → (空)
dig feeds.xiaoyuzhou.fm A +short → (空)
dig www.xiaoyuzhou.fm A +short  → (空)
```

`xiaoyuzhou.fm`、`feeds.xiaoyuzhou.fm`、`www.xiaoyuzhou.fm` 均无 A/AAAA/CNAME 记录。
域名的 TXT 记录存在（SPF + bio），说明域名已注册但未对外提供 web 服务 IP。

- 本地 DNS（IPv6 中国电信）：无法解析
- Google DNS (8.8.8.8)：无法解析

### 2. HTTP 请求

`requests.get()` 和 `curl` 对上述 URL 全部失败：
- Python requests：`SSLError(SSLEOFError)` / DNS resolution failure
- curl：`Could not resolve host`

### 3. Web 搜索

搜索 "feeds.xiaoyuzhou.fm"、"小宇宙 RSS feed"、"xiaoyuzhou podcast RSS" 等关键词，
未找到任何公开的 RSS feed URL 格式文档或社区确认。

### 4. 分析

小宇宙（xiaoyuzhou.fm）是一款中国播客 App，定位为移动端播客客户端。其内容
分发走自有 API（非标准 RSS），且：
- 域名无公网 A/AAAA 记录（可能仅通过 App 内 API 或中国境内 CDN 访问）
- 无公开文档说明 RSS feed URL 格式
- `feeds.xiaoyuzhou.fm` 子域名同样无法解析

## 决策

**本次测试环境（沙箱）未发现公开可用 RSS。**

当前实现暂不支持小宇宙原生链接。`XiaoyuzhouSource` adapter 继承 `SourceAdapter`（非 RSSSource），在
`__init__` 和 `list_episodes` 中抛出明确 ValueError，指引用户使用 RSS/Apple 链接。
如用户能提供播客原始 RSS URL，仍可走 RSS adapter。

## 后续

- 若用户能获取小宇宙播客的原始 RSS feed URL（播客创作者自托管），可直接用 RSS source
- 小宇宙 API 逆向（非公开 API）不在本项目范围内
- 如未来小宇宙开放 RSS，可改为继承 RSSSource

## 后续验证（2026-07-10）

后续验证发现小宇宙实际域名为 `xiaoyuzhoufm.com`（spike 测的 `xiaoyuzhou.fm` 无解析，
但 `www.xiaoyuzhoufm.com` 可正常访问）。该域名页面用 Next.js 渲染，
`<script id="__NEXT_DATA__" type="application/json">` 内嵌完整 JSON，含 episode/podcast 数据
（`props.pageProps.episode` / `props.pageProps.podcast`，后者含 `episodes` 列表与 `episodeCount`）。
通过解析 `__NEXT_DATA__` 实现了真实 `XiaoyuzhouSource` adapter（`src/podtranscribe/sources/xiaoyuzhou.py`），
支持 episode / podcast 两种 URL，无需 RSS feed。原 spike 的 graceful unsupported 结论已被此发现取代。
