from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def render_report(run: dict) -> bytes:
    output = BytesIO()
    styles = getSampleStyleSheet()
    metrics = run["metrics"]
    content = [
        Paragraph("RiskPilot AI · Portfolio Risk Assessment", styles["Title"]),
        Paragraph(escape(metrics["portfolio_name"]), styles["Heading1"]),
        Paragraph(escape(run["report"]["summary"]), styles["BodyText"]),
        Spacer(1, 12),
    ]

    def line(text: str):
        content.append(Paragraph(escape(text), styles["BodyText"]))

    content.append(Paragraph("Risk metrics", styles["Heading2"]))
    line(f"Portfolio value {metrics['total_value']:,.2f}")
    line(f"Annualized volatility {metrics['volatility_annual']:.2%}")
    line(f"Historical 95% one-day VaR {metrics['var_95_1d']:,.2f}")
    line(f"Historical 99% one-day VaR {metrics['var_99_1d']:,.2f}")
    line(f"Historical 99% one-day expected shortfall {metrics['expected_shortfall_99_1d']:,.2f}")
    line(f"Maximum drawdown {metrics['max_drawdown']:.2%}")
    line(f"Concentration HHI {metrics['concentration_hhi']:.4f}")
    content.append(Paragraph("Threshold findings", styles["Heading2"]))
    for alert in run["alerts"]:
        line(f"{alert['metric']} observed {alert['observed']:.2%} against a limit of {alert['limit']:.2%}.")
    if not run["alerts"]:
        line("No configured thresholds were exceeded.")
    content.append(Paragraph("Methodology and limitations", styles["Heading2"]))
    for assumption in metrics["assumptions"]:
        line(assumption)
    if run["report"]["sources"]:
        content.append(Paragraph("Policy evidence", styles["Heading2"]))
    for source in run["report"]["sources"]:
        line(f"{source['document']}, page {source['page']}, chunk {source['chunk']}")
        line(source["text"])
    SimpleDocTemplate(output, title="RiskPilot AI Portfolio Risk Assessment").build(content)
    return output.getvalue()
