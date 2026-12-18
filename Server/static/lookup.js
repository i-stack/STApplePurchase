const field = id => document.getElementById(id);
const form = document.querySelector("form");
const button = form.querySelector("button");
const status = field("status");
const results = field("results");
const date = value => value == null ? null : new Date(value).toLocaleString();

form.addEventListener("submit", async event => {
    event.preventDefault();
    button.disabled = true;
    results.replaceChildren();
    status.textContent = "正在查询 Apple…";
    try {
        const response = await fetch("/api/orders/lookup", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + field("token").value,
            },
            body: JSON.stringify({
                kind: field("kind").value,
                environment: field("environment").value,
                id: field("identifier").value.trim(),
            }),
        });
        const data = await response.json();
        if (!response.ok) {
            status.textContent = data.error || "查询失败，请稍后重试。";
            return;
        }

        status.textContent = data.environment + " · " + data.transactions.length + " 笔交易";
        for (const item of data.transactions) {
            const list = document.createElement("dl");
            for (const [label, value] of [
                ["交易号", item.transactionId],
                ["原始交易号", item.originalTransactionId],
                ["商品 ID", item.productId],
                ["商品名称", item.productName],
                ["购买时间", date(item.purchaseDate)],
                ["到期时间", date(item.expiresDate)],
                ["撤销时间", date(item.revocationDate)],
            ]) {
                const term = document.createElement("dt");
                term.textContent = label;
                const detail = document.createElement("dd");
                detail.textContent = value ?? "—";
                list.append(term, detail);
            }
            results.append(list);
        }
    } catch {
        status.textContent = "查询服务暂时不可用，请稍后重试。";
    } finally {
        button.disabled = false;
    }
});
