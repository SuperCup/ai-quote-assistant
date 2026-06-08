# AI Quote Assistant

企微接入的 AI 报价单辅助管理助手，用于把业务人员转发的客户确认邮件、报价 Excel 和相关附件整理为 PMS 报价单草稿。

当前提供两种交互方式：

- **企微应用交互**：通过企微回调接口接收消息（`/v1/wecom/callback`，正式加解密待补齐）。
- **终端交互**：`quote-assistant chat`，拖入或粘贴 `.eml` 路径即时解析。

（已移除浏览器 Web 演示页，不再提供前端 UI。）

## 当前状态

本项目已搭好可维护的核心框架：

- 企微自建应用接入层预留
- `.eml` 邮件递归解析
- Excel 报价表与产品科目模板解析
- 项目号、确认语、产品归属、科目归类规则
- DeepSeek/Kimi 可切换的大模型适配层
- PMS 草稿创建适配器预留
- 本地 JSON 草稿仓库
- PRD、架构说明、AI 维护指南

## 快速启动

```bash
cd /Users/luffy/Desktop/Project/ai-quote-assistant
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn quote_assistant.main:app --reload
```

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

本地处理一封邮件：

```bash
quote-assistant process-email "/path/to/mail.eml" \
  --subject-template-dir "/Users/luffy/Desktop/同步空间/自动化项目管理/产品科目模板"
```

终端持续交互（拖入或粘贴 `.eml` 路径后回车）：

```bash
quote-assistant chat
# 或直接
quote-assistant
```

支持 `help`、`last`、`issues`、`lines`、`template`、`memory`、`json on|off`、`exit`。
可通过环境变量 `SUBJECT_TEMPLATE_DIR` 指定产品科目模板目录。

终端中直接输入普通文字时，系统会提醒用户导出对客报价确认邮件并上传 `.eml`。
如果用户明确表示没有附件、希望直接提供信息创建报价，系统会提示“无客户确认凭证可能被财务驳回”，列出报价单所需字段，并根据后续输入生成手工草稿。

终端会话内置轻量记忆：记录用户输入、草稿摘要和缺失项，供后续模型编排使用。
生成报价单草稿后，当期会话自动结束；如果用户超过 2 小时无应答，也会判定旧会话结束并在下一次输入时开启新会话。
缺失信息会以单独的“补充提醒”块展示，不混入报价单正文。

邮件解析时会识别图片附件并给出 OCR 未覆盖的风险提示，避免报价信息只在图片中导致遗漏。
如果同一封邮件根据产品科目规则匹配到多个产品，系统会拆分生成多张报价单草稿；报价明细归属优先由大模型在候选产品之间判断，再用本地产品科目字典匹配科目并通过校验兜底。

## 目录结构

```text
src/quote_assistant/
  api/            HTTP API
  channels/       企微等消息渠道
  domain/         业务数据模型
  extraction/     抽取、归类、编排
  ingestion/      邮件、Excel、附件解析
  llm/            DeepSeek/Kimi 适配
  pms/            PMS 接口适配
  security/       脱敏与敏感数据处理
  storage/        本地草稿仓库
  validation/     报价单校验
docs/
  PRD.md
  ARCHITECTURE.md
  AI_MAINTENANCE_GUIDE.md
```

## 设计原则

1. 金额、日期、科目编码等关键字段优先用规则和系统字典处理。
2. 大模型负责理解和归类，不直接决定最终入库编码。
3. 客户确认必须来自导出的邮件或邮件链，截图确认不可作为有效凭证。
4. Excel 计算金额必须与邮件正文金额核对，不一致时转为人工补充。
5. PMS 还没有接口时使用 `PmsDraftAdapter` dry-run，后续替换为真实 API 适配器。
