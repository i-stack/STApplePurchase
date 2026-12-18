# App Store 内购实时查询

独立 Python 服务，提供浏览器后台和只读查询接口。

1. 编辑 `config.json`，填写 Bundle ID 和商品映射。要查生产交易，在 `environments` 中加入 `Production`，并填写 App Store Connect 中的数字 App Apple ID。商品映射用于后台展示。
2. 从 App Store Connect 的「用户和访问 → 集成 → App 内购买项目」获取内购密钥。从 [Apple PKI](https://www.apple.com/certificateauthority/) 下载 Apple 根证书（DER 格式）。
3. 通过部署环境设置以下变量。

| 变量 | 内容 |
| --- | --- |
| `IAP_CONFIG` | 可选，默认读取 `app.py` 同目录的 `config.json` |
| `IAP_PRIVATE_KEY_PATH` | 内购 .p8 私钥路径 |
| `IAP_KEY_ID` | 内购密钥 ID |
| `IAP_ISSUER_ID` | App Store Connect Issuer ID |
| `IAP_ROOT_CERT_PATHS` | Apple 根证书路径，多个路径用系统路径分隔符连接 |

在 Server 目录运行 `./start.sh`。脚本复用 `.venv`，缺少依赖时自动安装。交互运行时会提示输入尚未设置的环境变量，管理员令牌首次启动时自动生成并保存到 `certs/admin-token.txt`，后续启动复用。网页会自动填入该令牌；iOS 测试页仍需手动填写。

已有 `certs/admin-token.txt` 时，也可以在 Server 目录手动启动：

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
flask --app app run --host 127.0.0.1
```

打开 `http://127.0.0.1:5000/`。远程部署时使用生产 WSGI 服务和 HTTPS，并通过内部网络或访问代理限制访问。令牌由服务端写入页面输入框并随请求发送，因此能打开页面的人即可读取令牌，务必限制页面访问范围。

`GET /api/lookup/config` 返回查询服务的地址和管理员令牌，例如 `{"server":"http://127.0.0.1:5000","token":"…"}`，供 iOS 测试页自动填充「查询 Apple 交易」弹窗。该接口不需要令牌，与首页直接渲染令牌是同一暴露面，服务只应对本机或受信内网开放。

`POST /api/orders/lookup` 接收 `Authorization: Bearer <token>` 和 JSON，例如 `{"kind":"transaction","id":"1234567890","environment":"Sandbox"}`。收据订单号使用 `kind: "order"` 和 `Production`。成功响应包含已验签的交易摘要。时间字段为 Unix 毫秒。

`GET /api/products` 返回 `config.json` 中 `products` 的商品 ID 列表，例如 `{"products":[{"id":"com.example.app.monthly","name":"月度会员"}]}`，供客户端演示「服务器下发商品 ID」。该接口不需要令牌。

- [Apple 订单查询](https://developer.apple.com/documentation/appstoreserverapi/look-up-order-id)
- [Apple 交易详情](https://developer.apple.com/documentation/appstoreserverapi/get-transaction-info)
- [Apple 官方 Python 库](https://github.com/apple/app-store-server-library-python)
