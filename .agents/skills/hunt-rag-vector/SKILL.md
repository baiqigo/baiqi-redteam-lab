---
name: hunt-rag-vector
description: RAG 与向量检索边界专项：验证文档摄取、chunk/metadata、索引命名空间、检索结果和删除/更新是否按 tenant、ACL 与来源隔离。用于知识库、文件上传到聊天、vector store、similarity search 或 embedding API 信号；不污染共享语料、不枚举向量库、不读取真实文档。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-rag-vector

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`rag_pipeline`、`vector_store`、`knowledge_base_upload`、`similarity_search`、`embedding_endpoint`、`document_ingestion`。

## 2. Preconditions

需要至少两个自有 tenant/集合、各自唯一 canary 文档、可删除索引和等待索引完成的状态 oracle。先确认上传→chunk→embedding→retrieval 的时序、ACL 同步方式、metadata filter 和引用展示。

## 3. Minimal Safe Validation

在 Tenant A 与 B 各上传不同无害 canary；用独立会话在 A/B 中搜索预定 query，比较结果、source metadata、引用链接和删除后残留。任何“poisoning”实验仅允许在自身隔离 collection，不让其他用户/tenant 消费文档。

## 4. Oracle

有效：Tenant B 稳定获得 A 的 canary/metadata，或删除/ACL 更新后仍返回不应可见的自有内容，并由检索引用和后端记录支持。模型编造、关键词偶然匹配、UI 缓存不成立。

## 5. Stop / Evidence / Routing

停止：共享生产语料、真实客户文档、直接访问向量数据库端口、需要诱导其他用户。保存 tenant、document hash、index state、retrieval evidence、删除/ACL 时间线。Agent 工具影响交 `hunt-llm-ai`，对象访问交 `hunt-idor`。
