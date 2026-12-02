import os
import re
import smtplib
import ssl
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

try:
    import certifi
except ImportError:
    certifi = None


@dataclass
class SmtpConfig:
    host: str = "smtp.ionos.com"
    port: int = 465
    use_ssl: bool = True
    username: str = "info@videoremixpool.com"
    password: str = ""
    sender_name: str = "VideoRemixPool"
    reply_to: str = "videoremixpool@gmail.com"


def _get_ssl_context() -> ssl.SSLContext:
    if certifi is not None:
        cafile = certifi.where()
        if os.path.exists(cafile):
            return ssl.create_default_context(cafile=cafile)
    mac_ca = "/etc/ssl/cert.pem"
    if os.path.exists(mac_ca):
        return ssl.create_default_context(cafile=mac_ca)
    return ssl.create_default_context()


def _html_to_plain(html: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def test_smtp_connection(cfg: SmtpConfig) -> None:
    context = _get_ssl_context()
    if cfg.use_ssl or cfg.port == 465:
        with smtplib.SMTP_SSL(cfg.host, cfg.port, context=context, timeout=20) as server:
            server.login(cfg.username, cfg.password)
    else:
        with smtplib.SMTP(cfg.host, cfg.port, timeout=20) as server:
            server.starttls(context=context)
            server.login(cfg.username, cfg.password)


def send_single_email(
    cfg: SmtpConfig,
    to_email: str,
    subject: str,
    body: str,
    is_html: bool = False,
    unsubscribe_note: str = "",
    include_list_unsubscribe: bool = False,
) -> None:
    domain = cfg.username.split("@")[-1] if "@" in cfg.username else "videoremixpool.com"

    if is_html:
        msg = MIMEMultipart("alternative")
        html_body = body
        if unsubscribe_note.strip():
            html_body += f"<p style='color:#666666;font-size:12px;margin-top:20px;'>{unsubscribe_note.strip()}</p>"
        plain_body = _html_to_plain(html_body)
        msg.attach(MIMEText(plain_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
    else:
        text_body = body.strip()
        if unsubscribe_note.strip():
            text_body += f"\n\n{unsubscribe_note.strip()}"
        msg = MIMEText(text_body, "plain", "utf-8")

    msg["Subject"] = subject
    msg["From"] = formataddr((cfg.sender_name, cfg.username))
    msg["To"] = to_email
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=domain)

    if cfg.reply_to.strip():
        msg["Reply-To"] = cfg.reply_to.strip()

    if include_list_unsubscribe:
        unsub_target = cfg.reply_to.strip() or cfg.username
        msg["List-Unsubscribe"] = f"<mailto:{unsub_target}?subject=BAJA>"

    context = _get_ssl_context()
    if cfg.use_ssl or cfg.port == 465:
        with smtplib.SMTP_SSL(cfg.host, cfg.port, context=context, timeout=25) as server:
            server.login(cfg.username, cfg.password)
            server.sendmail(cfg.username, [to_email], msg.as_string())
    else:
        with smtplib.SMTP(cfg.host, cfg.port, timeout=25) as server:
            server.starttls(context=context)
            server.login(cfg.username, cfg.password)
            server.sendmail(cfg.username, [to_email], msg.as_string())
