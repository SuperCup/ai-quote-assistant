# 企微应用接入说明

## 结论

企微不能直接访问本机地址：

- `http://127.0.0.1:8765`
- `http://localhost:8765`
- 内网 IP

企微回调 URL 必须是企微服务器可以访问的公网 HTTPS 地址。因此本项目在未部署前不能直接和企微正式对接。

## 三种接入方式

### 1. 本地体验

适合验证解析能力，不接企微。

```bash
cd /Users/luffy/Desktop/Project/ai-quote-assistant
source .venv/bin/activate
uvicorn quote_assistant.main:app --reload --port 8765
```

浏览器访问：

```text
http://127.0.0.1:8765/docs
```

用 `POST /v1/process/local-email` 上传本地 `.eml` 路径和产品科目模板路径。

### 2. 临时联调：公网隧道

适合短期测试企微回调。

可选工具：

- `cloudflared tunnel --url http://127.0.0.1:8765`
- `ngrok http 8765`

隧道会生成一个临时 HTTPS 地址，例如：

```text
https://example.trycloudflare.com
```

企微后台回调 URL 填：

```text
https://example.trycloudflare.com/v1/wecom/callback
```

注意：

- 临时地址会变化，不适合生产。
- 当前项目只预留了回调占位接口。
- 正式接企微前必须补齐企微官方加解密校验逻辑。

### 3. 正式部署

适合生产使用。

推荐部署方式：

- 公司云服务器
- 内部 Kubernetes / Docker 服务
- 云函数或容器服务
- 能稳定提供公网 HTTPS 的 PaaS

正式部署后企微后台配置：

```text
URL: https://your-domain.com/v1/wecom/callback
Token: 与 .env 中 WECOM_CALLBACK_TOKEN 一致
EncodingAESKey: 与 .env 中 WECOM_ENCODING_AES_KEY 一致
```

## 正式对接还需要开发的内容

1. 企微回调 URL 验证：解密 `echostr` 并原样返回明文。
2. 消息解密：解析用户发来的文本、文件、图片消息。
3. 临时素材下载：根据 `media_id` 下载 `.eml`、Excel 或图片。
4. 处理任务入队：避免企微回调超时。
5. 结果回复：通过发送应用消息接口通知业务人员。
6. 幂等处理：同一消息不要重复创建草稿。

## 推荐开发顺序

1. 继续用本地 `/docs` 验证邮件解析和草稿 JSON。
2. 用 cloudflared 或 ngrok 做一次企微回调联调。
3. 完成企微加解密和素材下载。
4. PMS 接口可用后接入 `PmsHttpAdapter`。
5. 部署到正式 HTTPS 服务。
