---
name: hunt-shadow-api
description: 影子、遗留与版本化 API 专项：建立公开、旧版、移动端和文档 API 的版本/规范/行为差分，不自动访问不在范围的 host。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-shadow-api

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`api_version`、`deprecated_endpoint`、`legacy_route`、`mobile_api_traffic`、`openapi_document`、`undocumented_endpoint`。

## 2. Preconditions / Discovery

基于浏览器/Burp/公开规范记录 endpoint、method、auth、版本、owner 与当前 scope；先确认历史/移动 URL 仍属于同一授权资产。

## 3. Minimal Safe Validation

只对同一自有对象比较已文档与已确认 legacy/version route 的授权、schema 和业务语义；没有 live current evidence 只登记候选。

## 4. Oracle / False Positives

有效：范围内旧接口在自有身份上缺少当前接口已有的服务端校验/授权，且由权威读回确认。404、历史文档、第三方 mobile host 不成立。

## 5. Stop / Evidence / Routing

停止：跨 host 扩散、批量枚举、第三方/生产旧数据。保存 route/version/source、identity/object matrix、差分证据；对象转 `hunt-idor`，schema 转 `hunt-api-misconfig`。
