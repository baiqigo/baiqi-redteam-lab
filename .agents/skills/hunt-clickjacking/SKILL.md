---
name: hunt-clickjacking
description: 点击劫持与 UI redress 专项：验证敏感页面是否可被外部 frame 嵌入，以及在自有演示页中是否存在可完成的、非破坏性用户动作。用于缺少 CSP frame-ancestors / X-Frame-Options、敏感设置或支付确认页面；不诱导真实用户点击。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-clickjacking

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`missing_frame_ancestors`、`missing_x_frame_options`、`sensitive_ui_action`、`embedded_app`、`frameable_page`。

## 2. Preconditions

确认目标页面实际可被跨站嵌入（浏览器网络与 console），并有自有账户和无害、可撤销操作，例如打开预览/切换非安全偏好。需区分同源 iframe、允许的合作方 embed 与任意外部 origin。

## 3. Minimal Safe Validation

使用本地/自有演示页只加载目标的自有测试页面，验证 framing policy；如需动作，必须是可逆且不触发邮件、付款、权限变化或外部请求。检查是否有 CSRF、确认页、same-site 以及用户可见 UI 保护。

## 4. Oracle

有效：攻击者控制的外部 origin 能 frame 目标敏感页面，并在无需额外确认的情况下让自有账户完成预定义低风险动作。仅缺 header、页面可 iframe、或需要用户明确再次认证不够。

## 5. Stop / Evidence

停止：必须欺骗真实用户、不可撤销操作、第三方 iframe、浏览器策略阻断。保存响应 headers、浏览器 console/frame 截图、演示页面、可逆动作 before/after。修复关联 CSP 与 `hunt-csrf`。
