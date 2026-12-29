"""Форматирование сообщений для Telegram."""
from collections import defaultdict


def format_alerts_grouped(alerts: list) -> str:
    """
    Сформировать одно сообщение со списком алертов, сгруппированных по товару.

    alerts — список Alert (из notifier). Каждый Alert имеет:
      product_id, sku, name, stock, threshold, kind,
      cluster_name, days_left, ads_cluster.
    """
    if not alerts:
        return ""

    # Группируем по (sku, name)
    by_product: dict[tuple, list] = defaultdict(list)
    for a in alerts:
        by_product[(a.sku, a.name)].append(a)

    lines = ["⚠️ <b>Товары заканчиваются!</b>\n"]

    for idx, ((sku, name), items) in enumerate(by_product.items(), start=1):
        lines.append(f"{idx}. <b>{name}</b> (<code>{sku}</code>)")

        for a in items:
            cluster = a.cluster_name or "—"
            days = f"{a.days_left:.1f}" if a.days_left is not None else "?"
            lines.append(f"   • {cluster} — {days} дн. (остаток {a.stock})")

        lines.append("")

    lines.append("Пополните запас, чтобы не потерять позиции в выдаче.")
    return "\n".join(lines)


def format_alert(alert) -> str:
    """Одиночный алерт (используется для reminder/recovered, если нужно)."""
    if alert.kind == "recovered":
        cluster = f" [{alert.cluster_name}]" if getattr(alert, "cluster_name", "") else ""
        return (
            "✅ <b>Товар снова в наличии!</b>\n\n"
            f"<b>{alert.name}</b>{cluster}\n"
            f"Артикул: <code>{alert.sku}</code>\n"
            f"Остаток: <b>{alert.stock}</b> шт."
        )

    head = "🔁 <b>Напоминание: товар заканчивается</b>" if alert.kind == "reminder" else "⚠️ <b>Товар заканчивается!</b>"
    cluster = f"Кластер: <b>{alert.cluster_name}</b>\n" if getattr(alert, "cluster_name", "") else ""
    days = f"Хватит примерно на <b>{alert.days_left:.1f}</b> дн.\n" if getattr(alert, "days_left", None) is not None else ""
    return (
        f"{head}\n\n"
        f"<b>{alert.name}</b>\n"
        f"Артикул: <code>{alert.sku}</code>\n"
        f"{cluster}{days}"
        f"Остаток: <b>{alert.stock}</b> шт."
    )
