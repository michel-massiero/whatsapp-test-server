#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WhatsApp test webhook server — Nobre Corretora de Seguros (Meta Cloud API).

Stdlib only (no pip dependencies). Run:
    WHATSAPP_VERIFY_TOKEN=<token> python3 server.py
See README.md for the full setup (token generation, tunnel, test numbers).

Endpoints:
  GET  /health            -> {"status": "ok", ...} (no auth, local check)
  GET  /webhook           -> Meta webhook verification (hub.mode=subscribe)
  POST /webhook           -> inbound WhatsApp messages (signature-checked
                             when WHATSAPP_APP_SECRET is set)
  GET  /sessions          -> debug view of current sessions (local use)
  POST /admin/template    -> send an approved section-14 template (local use)

Config is via environment variables ONLY — never hardcode a token:
  WHATSAPP_VERIFY_TOKEN   token you invent and paste in the Meta dashboard
  WHATSAPP_ACCESS_TOKEN   temporary test token from the Meta dashboard
                          (absent = dry-run: replies are logged, not sent)
  WHATSAPP_PHONE_NUMBER_ID  1469863952882701 (test number, safe default)
  WHATSAPP_APP_SECRET     app secret, enables X-Hub-Signature-256 check
  WHATSAPP_EXCEPTION_NUMBERS  comma-separated numbers the bot must NEVER
                          answer (colaboradores, família...), any format,
                          e.g. "+55 11 98888-0077,5511999990080"
  PORT                    default 3000
  HOST                    default 127.0.0.1
"""
import copy
import hashlib
import hmac
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow import Engine, new_session, in_business_hours  # noqa: E402
from texts import TEMPLATES  # noqa: E402

BASE = Path(__file__).resolve().parent
SESSIONS_FILE = BASE / "sessions.json"
LOG_FILE = BASE / "logs" / "messages.jsonl"
PROCESSED_FILE = BASE / "processed.json"

VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID",
                                 "1469863952882701")
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
GRAPH_VERSION = "v21.0"


def normalize_number(raw):
    return "".join(c for c in str(raw or "") if c.isdigit())


def number_variants(digits):
    """Brazilian numbers with/without the 9th digit are the same person."""
    out = {digits}
    if len(digits) == 13 and digits.startswith("55") and digits[4] == "9":
        out.add(digits[:4] + digits[5:])
    elif len(digits) == 12 and digits.startswith("55"):
        out.add(digits[:4] + "9" + digits[4:])
    return out


EXCEPTION_NUMBERS = set()
EXCEPTION_CONFIGURED = 0
for _n in os.environ.get("WHATSAPP_EXCEPTION_NUMBERS", "").split(","):
    _d = normalize_number(_n)
    if _d:
        EXCEPTION_CONFIGURED += 1
        EXCEPTION_NUMBERS |= number_variants(_d)


def is_exception(sender):
    return bool(number_variants(normalize_number(sender)) & EXCEPTION_NUMBERS)

engine = Engine()

# ------------------------------------------------------- status replies
# Michel posts WhatsApp Status (stories) about his routine to engage
# clients (2026-12-11). A reply to a Status is a personal conversation
# for Michel — the bot must NOT answer it with the greeting/menu.
#
# Honest limitation: Meta does not publicly document an explicit
# "status reply" marker in the Cloud API / coexistence webhook. What is
# documented: quote-replies carry msg["context"] = {"from": ...,
# "id": <wamid of the quoted message>}. A Status reply quotes the
# status itself, whose wamid the bot never sent and never saw in the
# conversation. So detection is defensive:
#   (a) any explicit status marker if Meta ever sends one (checked in
#       msg/context: keys mentioning "status", or referred_product), or
#   (b) context.id present but UNKNOWN to this conversation.
# To make (b) work we record, per session, the wamids we know: messages
# the bot sent (from the Meta API response), Michel's app echoes, and
# the client's own inbound messages. A quote-reply to any of those is a
# normal message. Trade-off: quoting a message from before the bot was
# connected (unknown wamid) is treated as a Status reply — silence and
# pause for Michel, which is the safe failure mode. This can only be
# fully validated once the official number is connected and someone
# replies to a real Status.
KNOWN_IDS_LIMIT = 100
ACTIVE_STATES = ("collecting", "awaiting_ramo", "awaiting_lgpd",
                 "awaiting_summary", "awaiting_indicacao",
                 "awaiting_correction", "duvida_menu", "duvida_resolveu",
                 "duvida_free", "ja_sou_menu", "ja_sou_collect")


def remember_message_id(session, wamid):
    if not wamid:
        return
    ids = session.setdefault("known_message_ids", [])
    if wamid not in ids:
        ids.append(wamid)
        del ids[:-KNOWN_IDS_LIMIT]


def extract_sent_wamid(result):
    """Wamid from a Meta send response, or None (dry-run/error)."""
    try:
        return result["messages"][0]["id"]
    except (KeyError, IndexError, TypeError):
        return None


def is_status_reply(msg, session):
    context = msg.get("context") or {}
    # (a) Explicit markers, if Meta sends any.
    for container in (msg, context):
        for key in container:
            if "status" in str(key).lower():
                return True
    if context.get("referred_product") or msg.get("referred_product"):
        return True
    # (b) Quote-reply to a wamid this conversation has never seen.
    quoted = context.get("id")
    if quoted and quoted not in session.get("known_message_ids", []):
        return True
    return False


def handle_status_reply(session):
    """Silence for a Status reply. Pauses as "michel" (7-day return)
    unless an attendance is actively in progress — then the flow state
    is preserved untouched and only this message is ignored.
    "excecao" is never overwritten; a legacy "pessoal" pause becomes
    the temporary "michel" pause (menu option removed 2026-12-11)."""
    now = datetime.now(timezone.utc).isoformat()
    session["last_message_at"] = now
    session["tags"] = sorted(set(session.get("tags", []))
                             | {"resposta-status"})
    if session.get("paused") == "excecao":
        return session
    if session.get("state") in ACTIVE_STATES and not session.get("paused"):
        return session
    session.update(state="paused", paused="michel", paused_at=now,
                   step=None, branch=None)
    return session


# ---------------------------------------------------------------- storage

def _load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    tmp.replace(path)


def load_sessions():
    return _load_json(SESSIONS_FILE, {})


def save_sessions(sessions):
    _save_json(SESSIONS_FILE, sessions)


def log_event(direction, sender, payload):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "direction": direction,
        "sender": sender,
        "payload": payload,
    }
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- Meta API

def send_to_meta(to, payload):
    """Send one outbound payload. Dry-run (logged only) when no token."""
    body = {"messaging_product": "whatsapp", "to": to, **payload}
    log_event("outbound", to, body)
    if not ACCESS_TOKEN:
        print(f"[dry-run] would send to {to}: "
              f"{json.dumps(body, ensure_ascii=False)[:300]}", flush=True)
        return {"dry_run": True}
    url = (f"https://graph.facebook.com/{GRAPH_VERSION}/"
           f"{PHONE_NUMBER_ID}/messages")
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {ACCESS_TOKEN}",
                 "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", "replace")
        print(f"[meta-error] {exc.code}: {err}", flush=True)
        log_event("meta_error", to, {"code": exc.code, "body": err})
        return {"error": exc.code, "body": err}



def send_result_status(result):
    """Distingue tentativa × aceito pela API × rejeitado (Etapa 1.6).
    Dry-run conta como aceito simulado; erro da Meta é rejeitado;
    resposta com wamid é aceito pela API (entrega é status posterior)."""
    if not isinstance(result, dict):
        return "rejected"
    if result.get("error"):
        return "rejected"
    if result.get("dry_run"):
        return "accepted"
    return "accepted" if extract_sent_wamid(result) else "rejected"

def build_template_payload(template_name, to, params, document_media_id=None):
    """Section-14 approved template payload. params = [{{1}}, {{2}}, ...]."""
    tpl = TEMPLATES[template_name]
    payload = {
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": tpl["language"]},
            "components": [{
                "type": "body",
                "parameters": [{"type": "text", "text": str(p)}
                               for p in params],
            }],
        },
    }
    if tpl.get("header_document") and document_media_id:
        payload["template"]["components"].insert(0, {
            "type": "header",
            "parameters": [{"type": "document",
                            "document": {"id": document_media_id}}],
        })
    return payload


# ---------------------------------------------------------------- webhook

def verify_signature(raw_body, signature):
    if not APP_SECRET:
        return True  # test mode: secret not configured yet
    if not signature or not signature.startswith("sha256="):
        return False
    expected = hmac.new(APP_SECRET.encode("utf-8"), raw_body,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + expected, signature)


def process_inbound(payload):
    """Handle one Meta webhook payload. Returns (http_status, summary)."""
    sessions = load_sessions()
    processed = _load_json(PROCESSED_FILE, [])
    sent = 0          # aceitos pela API (ou dry-run)
    attempted = 0     # tentativas de envio
    failed = 0        # rejeitados pela Meta
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            # Coexistence: Michel replied from the WhatsApp Business app.
            # Meta mirrors it as smb_message_echoes; pause the bot in that
            # conversation so it never talks over him.
            if change.get("field") == "smb_message_echoes":
                for echo in value.get("message_echoes", []):
                    eid = echo.get("id")
                    if eid and eid in processed:
                        continue
                    if eid:
                        processed.append(eid)
                    recipient = echo.get("to")
                    if not recipient:
                        continue
                    log_event("michel_echo", recipient,
                              {"id": eid, "type": echo.get("type")})
                    session = sessions.get(recipient) or new_session(recipient)
                    remember_message_id(session, eid)
                    if session.get("paused") != "excecao":
                        now = datetime.now(timezone.utc).isoformat()
                        session.update(state="paused", paused="michel",
                                       paused_at=now, last_message_at=now)
                        session["tags"] = sorted(
                            set(session.get("tags", []))
                            | {"encaminhado-michel", "michel-respondeu"})
                    sessions[recipient] = session
                continue
            for msg in value.get("messages", []):
                mid = msg.get("id")
                if mid and mid in processed:
                    continue
                if mid:
                    processed.append(mid)
                sender = msg.get("from")
                if not sender:
                    continue
                log_event("inbound", sender, msg)
                session = sessions.get(sender) or new_session(sender)
                if is_exception(sender):
                    # Exception list: bot never answers, permanently.
                    now = datetime.now(timezone.utc).isoformat()
                    session.update(state="paused", paused="excecao",
                                   paused_at=now, last_message_at=now)
                    session["tags"] = sorted(
                        set(session.get("tags", [])) | {"excecao"})
                    sessions[sender] = session
                    continue
                if msg.get("type") == "reaction":
                    # A reaction (to a Status or any message) never gets
                    # a bot reply; state is left exactly as it was.
                    remember_message_id(session, mid)
                    sessions[sender] = session
                    continue
                if is_status_reply(msg, session):
                    remember_message_id(session, mid)
                    sessions[sender] = handle_status_reply(session)
                    continue
                remember_message_id(session, mid)
                # Mídia (áudio/foto/PDF/vídeo): tipo + id para o motor
                # confirmar recebimento sem fingir análise (Etapa 1.7).
                # Exceções, reações e Status já foram tratados acima e
                # continuam em silêncio.
                media_type = msg.get("type") if msg.get("type") in (
                    "audio", "voice", "image", "document", "video") else None
                media_id = None
                if media_type:
                    media_id = (msg.get(media_type) or {}).get("id")
                # Snapshot pré-mensagem: se TODOS os envios forem
                # rejeitados, a sessão volta ao estado anterior — o
                # fluxo não avança como se o cliente tivesse recebido
                # uma pergunta que não foi enviada (Etapa 1.6).
                snapshot = copy.deepcopy(session)
                text, interactive_id = None, None
                if msg.get("type") == "text":
                    text = msg.get("text", {}).get("body")
                elif msg.get("type") == "interactive":
                    inter = msg.get("interactive", {})
                    if inter.get("type") == "list_reply":
                        interactive_id = inter.get("list_reply", {}).get("id")
                    elif inter.get("type") == "button_reply":
                        interactive_id = inter.get("button_reply", {}).get("id")
                    text = inter.get("list_reply", {}).get("title") or \
                        inter.get("button_reply", {}).get("title")
                # "duvida_resolveu" state is handled inside the engine.
                outbounds, session = engine.handle(
                    session, text=text, interactive_id=interactive_id,
                    sender_name=value.get("contacts", [{}])[0]
                    .get("profile", {}).get("name"),
                    media_type=media_type, media_id=media_id)
                sessions[sender] = session
                results = []
                for out in outbounds:
                    attempted += 1
                    result = send_to_meta(sender, out)
                    status = send_result_status(result)
                    results.append((out, result, status))
                    if status == "accepted":
                        remember_message_id(session,
                                            extract_sent_wamid(result))
                        sent += 1
                    else:
                        failed += 1
                        log_event("send_rejected", sender,
                                  {"result": result})
                if outbounds and all(st == "rejected"
                                     for _, _, st in results):
                    # Nada chegou: rollback integral do avanço de fluxo
                    # (mantém ids conhecidos e marca a falha).
                    known = session.get("known_message_ids", [])
                    session = snapshot
                    session["known_message_ids"] = known
                    session["send_failed"] = {
                        "at": datetime.now(timezone.utc).isoformat(),
                        "payloads": len(outbounds)}
                    session["tags"] = sorted(
                        set(session.get("tags", [])) | {"envio-falhou"})
                elif any(st == "rejected" for _, _, st in results):
                    # Sucesso parcial: mantém o estado (reenviar tudo
                    # duplicaria o que chegou) e registra o que faltou
                    # para o operador, sem duplicar cotação.
                    session["undelivered"] = [
                        out for out, _, st in results if st == "rejected"]
                    session["tags"] = sorted(
                        set(session.get("tags", [])) | {"envio-falhou"})
                sessions[sender] = session
            # Statuses (delivered/read/failed) are logged, not answered.
            # Falha de entrega (aceito pela API, não entregue) fica
            # marcada na sessão para o operador — sem avançar fluxo.
            for st in value.get("statuses", []):
                log_event("status", st.get("recipient_id"), st)
                if st.get("status") == "failed":
                    rid = st.get("recipient_id")
                    if rid and rid in sessions:
                        sess = sessions[rid]
                        sess["delivery_failed"] = {
                            "at": datetime.now(timezone.utc).isoformat(),
                            "wamid": st.get("id"),
                            "errors": st.get("errors")}
                        sess["tags"] = sorted(
                            set(sess.get("tags", [])) | {"envio-falhou"})
                        sessions[rid] = sess
    save_sessions(sessions)
    _save_json(PROCESSED_FILE, processed[-500:])
    return 200, {"processed": len(processed), "replies_sent": sent,
                 "replies_attempted": attempted,
                 "replies_failed": failed}


# ---------------------------------------------------------------- public pages
# Política de Privacidade (LGPD) e instruções de exclusão de dados,
# servidas pelo próprio servidor para as URLs que a Meta exige no app
# (política de privacidade e exclusão de dados). HTML simples, sem
# dependências externas e sem cookies.

_PAGE_CSS = (
    "body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;"
    "margin:0;padding:24px 18px 48px;line-height:1.55;color:#1a1a1a;"
    "background:#fff}main{max-width:720px;margin:0 auto}"
    "h1{font-size:1.5rem;line-height:1.25}h2{font-size:1.1rem;margin-top:1.6em}"
    "p,li{font-size:1rem}a{color:#004F5E}.vigencia{color:#555}"
)


def _page(title, body_html):
    return (
        "<!DOCTYPE html>\n<html lang=\"pt-BR\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{title} — Nobre Corretora de Seguros</title>\n"
        f"<style>{_PAGE_CSS}</style>\n</head>\n<body>\n<main>\n"
        f"{body_html}\n</main>\n</body>\n</html>\n"
    )


PRIVACY_HTML = _page("Política de Privacidade", """
<h1>Política de Privacidade</h1>
<p class="vigencia">Atendimento pelo WhatsApp da Nobre Corretora de Seguros.
Vigência: 11/12/2026.</p>

<h2>1. Quem é o controlador dos seus dados</h2>
<p>Nobre MZ Corretora de Seguros Ltda, CNPJ 24.072.201/0001-62
(Nobre Corretora de Seguros), responsável pelo atendimento automatizado
e humano realizado pelo WhatsApp oficial da corretora.</p>
<p>Canal de contato para assuntos de privacidade e proteção de dados:
e-mail <a href="mailto:Michel@nobrecorretoradeseguros.com.br">
Michel@nobrecorretoradeseguros.com.br</a> ou WhatsApp
+55 11 97403-2908.</p>

<h2>2. Quais dados coletamos</h2>
<p>No atendimento pelo WhatsApp, coletamos os dados que você nos fornece
e os gerados na conversa:</p>
<ul>
<li>nome e número de telefone/WhatsApp;</li>
<li>e-mail, quando informado por você;</li>
<li>o conteúdo das mensagens trocadas no atendimento;</li>
<li>os dados necessários para cotação e contratação de seguro,
conforme o ramo. Exemplos: no seguro náutico, nome do proprietário da
embarcação, fabricante, modelo, ano, valor da embarcação e CEP de
pernoite ou marina; no seguro de automóvel, CPF, data de nascimento,
CEP de pernoite, placa e dados do veículo; nos demais ramos,
informações sobre o bem ou risco a ser segurado e sobre o
proponente/segurado.</li>
</ul>

<h2>3. Para que usamos os dados (finalidades)</h2>
<ul>
<li>responder dúvidas e prestar atendimento;</li>
<li>elaborar cotações de seguro solicitadas por você;</li>
<li>encaminhar propostas às seguradoras parceiras para cálculo,
análise e eventual emissão da apólice;</li>
<li>acompanhar a contratação, a vigência e a renovação do seguro;</li>
<li>cumprir obrigações legais e regulatórias aplicáveis ao setor de
seguros e à corretagem de seguros.</li>
</ul>

<h2>4. Bases legais (LGPD)</h2>
<p>Tratamos os dados com fundamento, conforme o caso, na execução de
contrato ou de procedimentos preliminares relacionados a contrato, a
pedido do titular (por exemplo, a elaboração da cotação que você
solicita), no legítimo interesse para o atendimento e na obrigação
legal ou regulatória.</p>

<h2>5. Com quem compartilhamos</h2>
<ul>
<li><strong>Seguradoras parceiras</strong>, para cálculo de prêmio,
análise de risco, emissão e gestão da apólice;</li>
<li><strong>Meta/WhatsApp</strong>, como plataforma de mensageria pela
qual o atendimento acontece, sujeita também às políticas da própria
plataforma;</li>
<li><strong>Prestadores de tecnologia</strong> que hospedam e operam o
atendimento automatizado, apenas na medida necessária para esse
serviço.</li>
</ul>
<p>Não vendemos dados pessoais e não os utilizamos para publicidade de
terceiros.</p>

<h2>6. Por quanto tempo guardamos (retenção)</h2>
<p>Guardamos os dados pelo tempo necessário ao atendimento, à cotação
e à relação contratual de seguro, e pelos prazos exigidos pela
legislação e pela regulação do setor. Encerrados esses prazos, os
dados são eliminados ou anonimizados.</p>

<h2>7. Seus direitos (LGPD, art. 18)</h2>
<p>Você pode solicitar, a qualquer momento: confirmação da existência
de tratamento; acesso aos dados; correção de dados incompletos,
inexatos ou desatualizados; anonimização, bloqueio ou eliminação de
dados desnecessários, excessivos ou tratados em desconformidade com a
LGPD; portabilidade; informação sobre as entidades com as quais
compartilhamos seus dados; e, quando o tratamento se basear em
consentimento, a sua revogação.</p>
<p>Para exercer qualquer direito, escreva para
<a href="mailto:Michel@nobrecorretoradeseguros.com.br">
Michel@nobrecorretoradeseguros.com.br</a> ou pelo WhatsApp
+55 11 97403-2908, identificando-se e indicando o pedido. Responderemos
em até 15 dias. Instruções específicas para exclusão de dados estão em
<a href="/exclusao-de-dados">/exclusao-de-dados</a>.</p>

<h2>8. Segurança</h2>
<p>Adotamos medidas técnicas e administrativas para proteger os dados
pessoais contra acessos não autorizados e situações acidentais ou
ilícitas de destruição, perda, alteração ou divulgação, com acesso
restrito às pessoas que precisam dos dados para o atendimento.</p>

<h2>9. Cookies</h2>
<p>Esta página não utiliza cookies de rastreamento nem ferramentas de
publicidade.</p>

<h2>10. Atualizações desta política</h2>
<p>Esta política pode ser atualizada para refletir mudanças no
atendimento ou na legislação. A versão vigente é a publicada nesta
página, com a data de vigência indicada no início.</p>
""")

DATA_DELETION_HTML = _page("Exclusão de Dados", """
<h1>Exclusão de Dados</h1>
<p class="vigencia">Atendimento pelo WhatsApp da Nobre Corretora de
Seguros. Vigência: 11/12/2026.</p>

<p>Você pode pedir a exclusão dos dados pessoais coletados no
atendimento pelo WhatsApp da Nobre Corretora de Seguros
(Nobre MZ Corretora de Seguros Ltda, CNPJ 24.072.201/0001-62).</p>

<h2>Como pedir</h2>
<ol>
<li>Envie o pedido para
<a href="mailto:Michel@nobrecorretoradeseguros.com.br">
Michel@nobrecorretoradeseguros.com.br</a> ou pelo WhatsApp
+55 11 97403-2908;</li>
<li>identifique-se com nome completo e o número de WhatsApp usado no
atendimento, para localizarmos os seus dados;</li>
<li>indique que o pedido é de exclusão de dados pessoais.</li>
</ol>

<h2>O que acontece depois</h2>
<p>Confirmamos o recebimento e concluímos a exclusão em até 15 dias,
comunicando você ao final. Dados que precisarmos manter por obrigação
legal ou regulatória do setor de seguros (por exemplo, registros de
apólices e propostas) serão mantidos apenas pelo prazo exigido e
eliminados depois; nesse caso, informaremos quais dados foram mantidos
e por quê.</p>

<p>Para outros direitos previstos na LGPD (acesso, correção,
portabilidade etc.), veja a
<a href="/privacidade">Política de Privacidade</a>.</p>
""")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep stdout clean
        sys.stderr.write("[http] " + fmt % args + "\n")

    def _json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _html(self, code, html):
        data = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(self.path)
        if parsed.path == "/privacidade":
            return self._html(200, PRIVACY_HTML)
        if parsed.path == "/exclusao-de-dados":
            return self._html(200, DATA_DELETION_HTML)
        if parsed.path == "/health":
            return self._json(200, {
                "status": "ok",
                "dry_run": not bool(ACCESS_TOKEN),
                "phone_number_id": PHONE_NUMBER_ID,
                "verify_token_set": bool(VERIFY_TOKEN),
                "app_secret_set": bool(APP_SECRET),
                "exception_numbers_count": EXCEPTION_CONFIGURED,
                "business_hours_brasilia": in_business_hours(),
            })
        if parsed.path == "/webhook":
            q = parse_qs(parsed.query)
            mode = q.get("hub.mode", [""])[0]
            token = q.get("hub.verify_token", [""])[0]
            challenge = q.get("hub.challenge", [""])[0]
            if mode == "subscribe" and token and token == VERIFY_TOKEN:
                data = challenge.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            return self._json(403, {"error": "verification failed"})
        if parsed.path == "/sessions":
            sessions = load_sessions()
            redacted = {
                s: {"state": v.get("state"), "branch": v.get("branch"),
                    "tags": v.get("tags"), "paused": v.get("paused"),
                    "indicacao": v.get("indicacao"),
                    "duvidas_pendentes": v.get("duvidas_pendentes", []),
                    "data": v.get("data"), "last_message_at": v.get("last_message_at")}
                for s, v in sessions.items()
            }
            return self._json(200, redacted)
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        from urllib.parse import urlparse
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b""
        if parsed.path == "/webhook":
            if not verify_signature(raw, self.headers.get("X-Hub-Signature-256")):
                return self._json(401, {"error": "bad signature"})
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "invalid json"})
            code, summary = process_inbound(payload)
            return self._json(code, summary)
        if parsed.path == "/admin/template":
            # Local operator use only: send an approved section-14 template.
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "invalid json"})
            try:
                payload = build_template_payload(
                    body["template"], body["to"], body.get("params", []),
                    body.get("document_media_id"))
            except KeyError as exc:
                return self._json(400, {"error": f"unknown template: {exc}"})
            result = send_to_meta(body["to"], payload)
            return self._json(200, result)
        return self._json(404, {"error": "not found"})


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "3000"))
    if not VERIFY_TOKEN:
        print("WARNING: WHATSAPP_VERIFY_TOKEN not set — webhook "
              "verification will fail. Set it before configuring Meta.",
              flush=True)
    if not ACCESS_TOKEN:
        print("INFO: WHATSAPP_ACCESS_TOKEN not set — running in DRY-RUN "
              "mode: replies are logged, nothing is sent to WhatsApp.",
              flush=True)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"WhatsApp test webhook listening on http://{host}:{port}",
          flush=True)
    print(f"  health:  http://{host}:{port}/health", flush=True)
    print(f"  webhook: http://{host}:{port}/webhook", flush=True)
    print(f"  dry-run: {not bool(ACCESS_TOKEN)}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.", flush=True)


if __name__ == "__main__":
    main()
