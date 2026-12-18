import hmac
import json
import os
import re
from pathlib import Path

from appstoreserverlibrary.api_client import APIException, AppStoreServerAPIClient
from appstoreserverlibrary.models.Environment import Environment
from appstoreserverlibrary.models.OrderLookupStatus import OrderLookupStatus
from appstoreserverlibrary.signed_data_verifier import SignedDataVerifier, VerificationException
from click import ClickException
from flask import Flask, jsonify, render_template, request
from requests.exceptions import RequestException


def create_app():
    config_path = Path(os.environ["IAP_CONFIG"]) if os.environ.get("IAP_CONFIG") else (
        Path(__file__).resolve().with_name("config.json")
    )
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ClickException(f"无法读取内购配置 {config_path}，请检查文件或设置 IAP_CONFIG") from error

    required = (
        "IAP_PRIVATE_KEY_PATH",
        "IAP_KEY_ID",
        "IAP_ISSUER_ID",
        "IAP_ROOT_CERT_PATHS",
    )
    missing = [name for name in required if not os.environ.get(name, "").strip()]
    if missing:
        raise ClickException("请先设置内购环境变量：" + ", ".join(missing))
    bundle_id = config["bundle_id"]
    environments = config["environments"]
    app_apple_id = config.get("app_apple_id")
    products = config.get("products", {})
    if not bundle_id or not environments or set(environments) - {"Production", "Sandbox"}:
        raise ValueError("配置必须包含 Bundle ID 和有效的查询环境")
    if "Production" in environments and (type(app_apple_id) is not int or app_apple_id <= 0):
        raise ValueError("Production 需要正整数 app_apple_id")

    token_path = Path(__file__).resolve().parent / "certs" / "admin-token.txt"
    try:
        token = token_path.read_bytes().strip()
    except OSError as error:
        raise ClickException("无法读取 Server/certs/admin-token.txt，请先运行 ./start.sh") from error
    if len(token) < 32:
        raise ValueError("admin-token.txt 中的令牌至少需要 32 字节")
    private_key = Path(os.environ["IAP_PRIVATE_KEY_PATH"]).read_bytes()
    roots = [Path(path).read_bytes() for path in os.environ["IAP_ROOT_CERT_PATHS"].split(os.pathsep)]
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        )
        return response

    @app.get("/")
    def index():
        return render_template("index.html", environments=environments, admin_token=token.decode("utf-8"))

    @app.get("/api/products")
    def product_list():
        # 商品 ID 不是机密（客户端本来就要拿它向 App Store 请求商品），因此不要求管理员令牌。
        return jsonify(products=[
            {"id": product_id, "name": (info or {}).get("name")}
            for product_id, info in products.items()
        ])

    @app.get("/api/lookup/config")
    def lookup_config():
        # 与首页一致，能访问本服务即可拿到管理员令牌；服务只应对本机或受信内网开放。
        return jsonify(server=request.host_url.rstrip("/"), token=token.decode("utf-8"))

    @app.post("/api/orders/lookup")
    def lookup():
        authorization = request.headers.get("Authorization", "").encode()
        if not hmac.compare_digest(authorization, b"Bearer " + token):
            return jsonify(error="管理员令牌无效"), 401

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="请输入有效的 JSON 查询参数"), 400
        kind, identifier, environment = (payload.get(key) for key in ("kind", "id", "environment"))
        if kind not in ("order", "transaction") or environment not in environments:
            return jsonify(error="查询类型或环境无效"), 400
        pattern = r"[A-Za-z0-9]{1,64}" if kind == "order" else r"[0-9]{1,64}"
        if not isinstance(identifier, str) or not re.fullmatch(pattern, identifier):
            return jsonify(error="编号格式无效"), 400
        if kind == "order" and environment != "Production":
            return jsonify(error="收据订单号仅支持 Production"), 400

        apple_environment = Environment(environment)
        client = AppStoreServerAPIClient(
            private_key, os.environ["IAP_KEY_ID"], os.environ["IAP_ISSUER_ID"],
            bundle_id, apple_environment,
        )
        verifier = SignedDataVerifier(roots, True, apple_environment, bundle_id, app_apple_id)
        try:
            if kind == "order":
                result = client.look_up_order_id(identifier)
                if result.status == OrderLookupStatus.INVALID:
                    return jsonify(error="Apple 未找到该订单"), 404
                signed_transactions = result.signedTransactions
                if result.status != OrderLookupStatus.VALID or not signed_transactions:
                    return jsonify(error="Apple 返回了无法识别的订单结果"), 502
            else:
                signed_transactions = [client.get_transaction_info(identifier).signedTransactionInfo]

            transactions = []
            for signed in signed_transactions:
                if not signed:
                    return jsonify(error="Apple 未返回已签名交易"), 502
                item = verifier.verify_and_decode_signed_transaction(signed)
                transactions.append({
                    "transactionId": item.transactionId,
                    "originalTransactionId": item.originalTransactionId,
                    "productId": item.productId,
                    "productName": products.get(item.productId, {}).get("name"),
                    "purchaseDate": item.purchaseDate,
                    "expiresDate": item.expiresDate,
                    "revocationDate": item.revocationDate,
                })
            return jsonify(environment=environment, transactions=transactions)
        except APIException as error:
            status = error.http_status_code
            if status == 404:
                return jsonify(error="Apple 未找到该交易"), 404
            if status == 429:
                return jsonify(error="Apple 查询限流，请稍后重试"), 429
            return jsonify(error="Apple 查询失败", appleStatus=status), 502
        except VerificationException:
            return jsonify(error="Apple 交易签名验证失败"), 502
        except RequestException:
            return jsonify(error="暂时无法连接 Apple"), 502

    return app
