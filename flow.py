# -*- coding: utf-8 -*-
"""Flow engine for the Nobre Corretora WhatsApp bot (v3 flow, Brazil).

Pure logic: given a session dict and an inbound message (text and/or an
interactive reply id), returns a list of outbound Meta payloads (without
the `to` field — the server adds it) and the updated session.

Rules implemented from the v3 document:
- First message: clear intent skips the menu; greeting-only shows Texto 0
  + main list; ambiguity shows Texto 0.2 + main list.
- Quote in first message takes priority over "Pessoal".
- Menu principal com "Particular" como 4ª opção (Michel, 2026-12-11):
  ninguém fica fora do robô para sempre por clicar numa opção.
  "Particular"/"pessoal" digitado (ou botão antigo main_pessoal) ->
  Texto 5.7 e pausa temporária "michel", reativação após 7 dias.
  Só a lista de exceções é permanente sem resposta.
- "quero falar com o Michel" anywhere -> Texto 5.4, paused, 7-day
  reactivation or when Michel ends the attendance.
- LGPD Texto 0.1 before the FIRST question that asks for personal data
  (nome completo, CPF, data de nascimento, CEP). Exception: "Já sou
  cliente" path never gets Texto 0.1.
- Náutico: 6 questions; Essor defaults (nome da embarcação A DEFINIR,
  franquia máxima, RC R$ 30.000, transporte terrestre) are internal only
  and are NEVER shown to the client — not even in the summary.
  Missing required data -> Texto 14, never advance.
- Business hours (America/Sao_Paulo 08:30-18:00): Texto 10 inside,
  Texto 10F outside.
- 2 failed understandings -> Texto 13.1 + forward to Michel (Texto 5.4
  behaviour). Missing required data is NOT an error (Texto 14).
- MENU / VOLTAR at any time returns to Texto 1 + main list.
- Scope: only Nobre Corretora subjects (seguros, cotações, clientes).
"""

import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from texts import (
    MAIN_LIST, RAMO_LIST, JA_SOU_LIST, DUVIDA_LIST, ESTADO_CIVIL_LIST,
    TEXTO_0, TEXTO_0_1, TEXTO_0_2, TEXTO_1, TEXTO_2,
    TEXTO_3N, TEXTO_3N_1, TEXTO_3N_2, TEXTO_3N_2_OUTRO, TEXTO_3N_3,
    TEXTO_3N_4, TEXTO_3N_5, TEXTO_3N_6, TEXTO_9N_TEMPLATE, TEXTO_INDICACAO,
    TEXTO_3A, TEXTO_3A_1, TEXTO_3A_2, TEXTO_3A_3, TEXTO_3A_4, TEXTO_3A_5,
    TEXTO_3A_6, TEXTO_3A_7, TEXTO_3A_ESTADO_CIVIL, TEXTO_3A_ZERO_KM,
    TEXTO_3A_UF_NF, TEXTO_3A_COND_18_25,
    TEXTO_3R, TEXTO_3S, TEXTO_3S_IDADES, TEXTO_3V, TEXTO_3E, TEXTO_3O,
    TEXTO_4, TEXTO_4_1, TEXTO_4_3, TEXTO_4_6, TEXTO_4_7, TEXTO_4_8,
    TEXTO_FAQ_NAUTICO_APRESENTACAO, TEXTO_FAQ_NAUTICO_TRANSPORTE,
    TEXTO_FAQ_NAUTICO_FURTO_SIMPLES, TEXTO_FAQ_NAUTICO_ASSISTENCIA,
    TEXTO_FAQ_NAUTICO_PERNOITE, TEXTO_FAQ_NAUTICO_COMPETICAO,
    TEXTO_FAQ_NAUTICO_BOLETO, TEXTO_FAQ_NAUTICO_VISTORIA,
    TEXTO_FAQ_NAUTICO_VISTORIA_PRECO, TEXTO_FAQ_NAUTICO_SINISTRO,
    TEXTO_5, TEXTO_5_1, TEXTO_5_2, TEXTO_5_3, TEXTO_5_4, TEXTO_5_5,
    TEXTO_5_6_TEMPLATE, TEXTO_5_7,
    TEXTO_9_TEMPLATE, TEXTO_10, TEXTO_10F, TEXTO_10_1, TEXTO_11,
    TEXTO_13, TEXTO_13_1, TEXTO_14_TEMPLATE, TEXTO_HORARIO, TEXTO_CANCELAR,
    TEXTO_AGRADECIMENTO,
)

TEXTO_PENDENTE = (
    "Sem problema. Deixei sua cotação pausada aqui, com os dados que "
    "você já me passou — nada foi enviado ainda.\n\n"
    "Quando tiver essa informação, é só tocar em Continuar cotação "
    "ou escrever CONTINUAR que a gente retoma de onde parou. Se "
    "preferir, posso passar sua conversa para o Michel."
)

BR_TZ = ZoneInfo("America/Sao_Paulo")
BUSINESS_START = (8, 30)
BUSINESS_END = (18, 0)

# ---------------------------------------------------------------- helpers

def norm(s):
    """Lowercase, strip accents, collapse whitespace — for matching only."""
    s = (s or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def first_name(full):
    parts = (full or "").strip().split()
    return parts[0] if parts else "você"


def in_business_hours(now=None):
    now = now or datetime.now(BR_TZ)
    start = now.replace(hour=BUSINESS_START[0], minute=BUSINESS_START[1],
                        second=0, microsecond=0)
    end = now.replace(hour=BUSINESS_END[0], minute=BUSINESS_END[1],
                      second=0, microsecond=0)
    return start <= now < end


def text_msg(body):
    return {"type": "text", "text": {"preview_url": False, "body": body}}


def list_msg(body, button_text, options, section_title="Opções"):
    rows = [{"id": oid, "title": title} for oid, title in options]
    return {
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body},
            "action": {
                "button": button_text,
                "sections": [{"title": section_title, "rows": rows}],
            },
        },
    }


def buttons_msg(body, buttons):
    """buttons: list of (id, title<=20 chars)."""
    return {
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": bid, "title": title}}
                    for bid, title in buttons
                ]
            },
        },
    }


def main_list_msg(body):
    return list_msg(body, "Escolher", MAIN_LIST)


# ---------------------------------------------------------------- session

def new_session(sender):
    return {
        "sender": sender,
        "state": "new",          # see engine states below
        "tags": [],
        "data": {},              # collected quote/client data
        "branch": None,          # nautico | auto | residencial | ...
        "step": None,            # current question key
        "lgpd_done": False,
        "lgpd_pending": None,    # state to resume after LGPD "Sim"
        "errors": 0,             # consecutive un-understood replies
        "paused": None,          # None | "michel" | "excecao"
                                 # ("pessoal" legado = pausa michel)
        "paused_at": None,
        "last_message_at": None,
        "first_name": None,
        "duvidas_pendentes": [],  # dúvidas registradas durante a cotação
        "known_message_ids": [],  # wamids seen/sent (status-reply check)
    }


# ---------------------------------------------------------------- engine

class Engine:
    def __init__(self, now=None):
        self.now = now  # injectable datetime for tests

    # -- public entry -------------------------------------------------
    def handle(self, session, text=None, interactive_id=None, sender_name=None,
               media_type=None, media_id=None):
        """Returns (outbound_payloads, updated_session)."""
        out = []
        prev_last = session.get("last_message_at")
        session["last_message_at"] = (self.now or datetime.now(BR_TZ)).isoformat()

        # Paused conversations: bot stays silent (Michel is talking).
        # "michel" pause reactivates after 7 days without any message in
        # the conversation. Legacy "pessoal" sessions (before the menu
        # option was removed, Michel 2026-12-11) reactivate the same
        # way; only "excecao" (exception list) never reactivates.
        if session.get("paused") in ("michel", "pessoal") \
                and self._pause_expired(prev_last):
            session.update(paused=None, paused_at=None, state="idle",
                           step=None, branch=None)
        elif session.get("paused"):
            return self._handle_paused(session, text, interactive_id)

        # Mídia básica (Etapa 1.7): áudio/foto/PDF são reconhecidos,
        # nunca tratados como vazio/inválido nem como analisados.
        # Confirma recebimento, preserva cotação (branch/step/data) e
        # encaminha ao Michel, que vê o arquivo na conversa.
        if media_type in ("audio", "voice", "image", "document", "video"):
            rotulo = {"audio": "seu áudio", "voice": "seu áudio",
                      "image": "sua foto", "document": "seu documento",
                      "video": "seu vídeo"}[media_type]
            session.setdefault("midia_recebida", []).append(
                {"tipo": media_type, "id": media_id})
            session.update(state="paused", paused="michel",
                           paused_at=session["last_message_at"])
            session["tags"] = sorted(set(session.get("tags", []))
                                     | {"midia-recebida",
                                        "encaminhado-michel"})
            return [text_msg(
                f"Recebi {rotulo}, obrigado! 👍\n\n"
                "Por aqui eu ainda não consigo ouvir nem ler arquivos, "
                "então já passei sua conversa para o Michel, que vai "
                "ver o que você enviou e te responder pessoalmente. "
                "Se for urgente, pode escrever aqui também.")], session

        # Global shortcuts, valid in any state (doc §3 / §4).
        t = norm(text or "")
        # Botão Particular vale em qualquer etapa; a palavra digitada
        # só fora da coleta — "Particular" também é resposta válida de
        # uso do carro no questionário auto e nunca pode ser sequestrada.
        _typed_particular = (
            not interactive_id
            and session.get("state") not in ("collecting", "awaiting_lgpd",
                                             "confirming", "correcting")
            and (t in ("particular", "assunto particular",
                       "pessoal", "e pessoal", "eh pessoal",
                       "assunto pessoal")
                 or t.startswith("e pessoal ")
                 or t.startswith("e particular ")))
        if interactive_id in ("main_particular", "main_pessoal") \
                or _typed_particular:
            return self._to_pessoal(session)
        if ("falar com o michel" in t or "quero falar com o michel" in t
                or interactive_id == "ja_michel"):
            return self._to_michel(session)
        if t in ("menu", "voltar") or interactive_id == "voltar_menu":
            session.update(state="idle", step=None, branch=None)
            return [main_list_msg(TEXTO_1)], session

        # Urgência/venda têm precedência sobre cotação e menus
        # (Etapa 1.2): acontecimento real vai para assistência/
        # sinistro aprovado; hipotético ("se eu bater, cobre?") é
        # dúvida; "vendi" é alteração/cancelamento, nunca cotação nova.
        if not interactive_id and text:
            routed = self._route_urgency_or_sale(session, text)
            if routed is not None:
                return routed

        state = session.get("state", "new")

        # Botão antigo/incompatível (Etapa 1.1): clique de menu anterior
        # nunca vira resposta de dado. Preserva a cotação e reapresenta
        # a pergunta/etapa atual, sem contar como erro de entendimento.
        if interactive_id and not self._interactive_expected(session, interactive_id):
            return self._reask_current(session), session

        if state in ("new", "idle"):
            return self._handle_first(session, text, interactive_id, sender_name)
        if state == "awaiting_ramo":
            return self._handle_ramo(session, text, interactive_id)
        if state == "awaiting_lgpd":
            return self._handle_lgpd(session, text, interactive_id)
        if state == "quote_pending":
            return self._handle_pending(session, text, interactive_id)
        if state == "collecting":
            return self._handle_collect(session, text, interactive_id)
        if state == "awaiting_summary":
            return self._handle_summary(session, text, interactive_id)
        if state == "awaiting_indicacao":
            return self._handle_indicacao(session, text, interactive_id)
        if state == "duvida_menu":
            return self._handle_duvida_menu(session, text, interactive_id)
        if state == "duvida_resolveu":
            return self.handle_resolveu(session, text, interactive_id)
        if state == "duvida_free":
            return self._handle_duvida_free(session, text, interactive_id)
        if state == "ja_sou_menu":
            return self._handle_ja_sou_menu(session, text, interactive_id)
        if state == "ja_sou_collect":
            return self._handle_ja_sou_collect(session, text, interactive_id)
        if state == "awaiting_correction":
            return self._handle_correction(session, text, interactive_id)
        if state == "done":
            return self._handle_done(session, text, interactive_id,
                                     sender_name)
        return [main_list_msg(TEXTO_1)], session


    # -- botões antigos / reapresentar etapa atual (Etapa 1.1) ----------
    def _interactive_expected(self, session, iid):
        state = session.get("state", "new")
        step = session.get("step")
        branch = session.get("branch")
        if iid in ("main_particular", "main_pessoal", "ja_michel", "voltar_menu"):
            return True  # atalhos globais aprovados
        if state in ("new", "idle", "done"):
            return iid.startswith("main_")
        if state == "awaiting_ramo":
            return iid.startswith("ramo_")
        if state == "awaiting_lgpd":
            return iid in ("lgpd_sim", "lgpd_nao")
        if state == "collecting":
            if iid == "vou_enviar_agora":
                return True
            if branch == "nautico":
                if step == "inicio_nautico":
                    return iid == "vamos_la_nautico"
                if step == "fabricante":
                    return iid in ("fab_seadoo", "fab_yamaha", "fab_outro")
                return False
            if branch == "auto":
                expected = {
                    "estado_civil": ("ec_casado", "ec_solteiro",
                                     "ec_divorciado", "ec_viuvo"),
                    "zero_km": ("zero_sim", "zero_nao"),
                    "uso": ("uso_particular", "uso_trabalho", "uso_app"),
                    "garagem": ("garagem_sim", "garagem_nao"),
                    "condutores_18_25": ("cond1825_sim", "cond1825_nao"),
                    "seguro_atual": ("seg_renovacao", "seg_novo"),
                }
                return iid in expected.get(step, ())
            return False
        if state == "quote_pending":
            return iid in ("continuar_cotacao", "pending_michel")
        if state == "awaiting_summary":
            return iid in ("confirmar_enviar", "corrigir", "cancelar")
        if state == "awaiting_indicacao":
            return iid == "indicacao_pular"
        if state == "duvida_menu":
            return iid.startswith("duvida_")
        if state == "duvida_resolveu":
            return iid in ("outra_duvida", "quero_cotacao",
                           "resolveu_sim", "falar_michel")
        if state == "ja_sou_menu":
            return iid.startswith("ja_")
        return False

    def _reask_current(self, session):
        """Reapresenta a pergunta/etapa atual sem alterar dados, passo
        nem contador de erros (botão antigo, dúvida no meio, mídia)."""
        state = session.get("state", "new")
        step = session.get("step")
        branch = session.get("branch")
        if state == "awaiting_ramo":
            return [list_msg(TEXTO_2, "Ver seguros", RAMO_LIST)]
        if state == "awaiting_lgpd":
            return [buttons_msg(TEXTO_0_1, [
                ("lgpd_sim", "Sim, continuar"),
                ("lgpd_nao", "Não, obrigado")])]
        if state == "collecting" and branch == "nautico":
            if step == "inicio_nautico":
                return [buttons_msg(TEXTO_3N, [
                    ("vamos_la_nautico", "Vamos lá"),
                    ("voltar_menu", "Voltar ao menu")])]
            if step == "fabricante_outro":
                return [text_msg(TEXTO_3N_2_OUTRO)]
            out, _ = self._ask_nautico_next(session)
            return out
        if state == "collecting" and branch == "auto":
            return self._ask_auto_step(session, step or "nome")
        if state == "collecting":
            if branch == "saude" and step == "idades_saude":
                return [text_msg(TEXTO_3S_IDADES)]
            intro = {"residencial": TEXTO_3R, "saude": TEXTO_3S,
                     "vida": TEXTO_3V, "empresarial": TEXTO_3E,
                     "outro": TEXTO_3O}.get(branch, TEXTO_1)
            return [text_msg(intro)]
        if state == "quote_pending":
            return [buttons_msg(TEXTO_PENDENTE, [
                ("continuar_cotacao", "Continuar cotação"),
                ("pending_michel", "Falar com o Michel")])]
        if state == "awaiting_summary":
            out, _ = self._summary(session)
            return out
        if state == "awaiting_indicacao":
            return [buttons_msg(TEXTO_INDICACAO, [
                ("indicacao_pular", "Prefiro não dizer")])]
        if state == "duvida_menu":
            return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)]
        if state == "duvida_resolveu":
            return [buttons_msg(TEXTO_4_8, [
                ("outra_duvida", "Tenho outra dúvida"),
                ("quero_cotacao", "Fazer cotação"),
                ("voltar_menu", "Menu principal")])]
        if state == "duvida_free":
            return [text_msg(TEXTO_4_6)]
        if state == "ja_sou_menu":
            return [list_msg(TEXTO_5, "Escolher", JA_SOU_LIST)]
        if state == "ja_sou_collect":
            return [text_msg({"boleto": TEXTO_5_2,
                              "renovacao": TEXTO_5_3}.get(step, TEXTO_5_5))]
        if state == "awaiting_correction":
            return [text_msg("Qual dado você quer corrigir? Escreva o "
                             "nome do dado.")]
        return [main_list_msg(TEXTO_1)]


    def _route_urgency_or_sale(self, session, text):
        """Returns (out, session) or None. Real event -> assistência/
        sinistro aprovado (náutico: Michel, nunca 0800 Essor).
        Hypothetical coverage question -> caminho de dúvida.
        Sale -> alteração/cancelamento com o Michel; sale+purchase ->
        substituição (nova cotação do ramo certo)."""
        t = norm(text or "")
        kind = _urgency_or_sale_kind(t)
        if not kind:
            return None
        nautico = any(k in t for k in (
            "jetski", "jet ski", "jet-ski", "lancha", "embarcacao",
            "sea-doo", "seadoo", "nautico"))
        if kind == "hipotetico":
            if session.get("state") in ("collecting", "awaiting_summary",
                                        "awaiting_indicacao"):
                # Dúvida durante a cotação (Michel, 2026-12-11):
                # registra e continua a coleta, sem interromper.
                return self._register_doubt(session, text)
            session.update(state="duvida_free")
            return self._handle_duvida_free(session, text, None)
        if kind == "venda_compra":
            # Substituição: cotação nova do bem comprado.
            session.update(state="idle", step=None, branch=None, data={})
            if nautico:
                return self._start_nautico(session, text)
            return self._start_auto(session, text)
        if kind == "venda":
            session["data"]["pedido"] = (text or "").strip()
            session.update(state="paused", paused="michel",
                           paused_at=session["last_message_at"])
            session["tags"] = sorted(set(session.get("tags", []))
                                     | {"venda-cancelamento",
                                        "encaminhado-michel"})
            return [text_msg(
                "Entendi. Como você vendeu, isso é uma alteração ou "
                "cancelamento do seguro — a gente trata direto com o "
                "Michel, para não manter cobertura de um bem que não é "
                "mais seu.\n\nJá passei sua conversa para ele aqui "
                "mesmo. Se souber, já deixa escrito qual é o seguro e, "
                "se tiver, o número da apólice.")], session
        # kind == "urgencia"
        session["data"]["pedido"] = (text or "").strip()
        session.update(state="paused", paused="michel",
                       paused_at=session["last_message_at"])
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"assistencia-sinistro",
                                    "encaminhado-michel"})
        if nautico:
            return [text_msg(TEXTO_FAQ_NAUTICO_SINISTRO)], session
        return [text_msg(TEXTO_5_1)], session


    # -- cotação pendente (Etapa 1.3) ----------------------------------
    def _pause_quote_pending(self, session):
        session["pending"] = {"branch": session.get("branch"),
                              "step": session.get("step")}
        session.update(state="quote_pending")
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"cotacao-pendente"})
        return [buttons_msg(TEXTO_PENDENTE, [
            ("continuar_cotacao", "Continuar cotação"),
            ("pending_michel", "Falar com o Michel")])], session

    def _handle_pending(self, session, text, interactive_id):
        t = norm(text or "")
        if interactive_id == "pending_michel":
            return self._to_michel(session)
        if interactive_id == "continuar_cotacao" or t in (
                "continuar", "continuar cotacao", "voltei", "pronto"):
            pend = session.pop("pending", {}) or {}
            session.update(state="collecting",
                           branch=pend.get("branch") or session.get("branch"),
                           step=pend.get("step") or session.get("step"))
            session["tags"] = [x for x in session.get("tags", [])
                               if x != "cotacao-pendente"]
            return self._reask_current(session), session
        if not text or _is_deferral(t) or _is_greeting_text(t):
            # Retorno sem o dado: oferece continuidade, sem lembrete
            # automático e sem perder o que já foi coletado.
            return self._reask_current(session), session
        # Cliente voltou já com a informação: retoma e processa a
        # resposta no passo pendente.
        pend = session.pop("pending", {}) or {}
        session.update(state="collecting",
                       branch=pend.get("branch") or session.get("branch"),
                       step=pend.get("step") or session.get("step"))
        session["tags"] = [x for x in session.get("tags", [])
                           if x != "cotacao-pendente"]
        return self._handle_collect(session, text, interactive_id)

    def _handle_done(self, session, text, interactive_id, sender_name):
        """After a finished attendance (Michel, 2026-12-11): a simple
        acknowledgement/thanks ("Ok, fico no aguardo") gets a short
        thank-you, not the restart question. A new doubt goes to the
        dúvidas menu. Anything with a clear intent routes as a first
        message."""
        t = norm(text or "")
        if _is_acknowledgement(t, text):
            session.update(state="idle", step=None)
            return [text_msg(TEXTO_AGRADECIMENTO)], session
        if _is_doubt(t, text):
            session.update(state="duvida_menu", step=None)
            return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)], session
        session.update(state="idle", step=None)
        return self._handle_first(session, text, interactive_id, sender_name)

    # -- forwarding / pausing -----------------------------------------
    def _to_pessoal(self, session):
        # "Particular" no menu (Michel, 2026-12-11): quem clica ou
        # digita "particular"/"pessoal"/"é pessoal" é atendido
        # pelo Michel agora, mas a pausa é temporária ("michel", volta
        # após 7 dias) — nunca permanente. Permanente só a lista de
        # exceções. Texto 5.7 continua sendo a única mensagem aqui.
        session.update(state="paused", paused="michel",
                       paused_at=session["last_message_at"])
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"pessoal", "encaminhado-michel"})
        return [text_msg(TEXTO_5_7)], session

    def _to_michel(self, session):
        session.update(state="paused", paused="michel",
                       paused_at=session["last_message_at"])
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"encaminhado-michel"})
        return [text_msg(TEXTO_5_4)], session

    def _pause_expired(self, prev_last_iso):
        if not prev_last_iso:
            return False
        try:
            prev = datetime.fromisoformat(prev_last_iso)
        except ValueError:
            return False
        now = self.now or datetime.now(BR_TZ)
        if prev.tzinfo is None:
            prev = prev.replace(tzinfo=BR_TZ)
        return (now - prev).days >= 7

    def _handle_paused(self, session, text, interactive_id):
        # Bot stays silent while Michel attends (no automatic reply,
        # no reminder). Reactivation after 7 days is handled in
        # handle(); "excecao" never reactivates.
        return [], session

    # -- first message / idle -----------------------------------------
    def _handle_first(self, session, text, interactive_id, sender_name):
        t = norm(text or "")
        iid = interactive_id or ""

        # Remember who referred the client, when they say so themselves
        # ("o João me indicou") — so the referral question is skipped later.
        if not session.get("indicacao"):
            ind = _extract_indicacao(text)
            if ind:
                session["indicacao"] = ind

        if iid == "main_cotacao":
            return self._start_quote(session, None)
        if _is_quote_intent(t):
            return self._start_quote(session, text)
        if iid == "main_duvida" or t in ("2", "duvida", "pergunta"):
            session.update(state="duvida_menu")
            return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)], session
        if iid == "main_ja_sou" or t in ("3", "ja sou cliente", "sou cliente",
                                         "minha apolice"):
            session.update(state="ja_sou_menu")
            return [list_msg(TEXTO_5, "Escolher", JA_SOU_LIST)], session
        if iid in ("main_particular", "main_pessoal") or t == "4":
            return self._to_pessoal(session)
        if _is_hours_question(t):
            # Pergunta sobre horário de funcionamento: resposta pronta
            # (Texto horário) + menu principal, sem encaminhar ao Michel.
            session.update(state="idle")
            return [main_list_msg(TEXTO_HORARIO)], session
        if _is_greeting_only(t):
            session.update(state="idle")
            return [main_list_msg(TEXTO_0)], session
        if t in ("1", "cotacao", "quero cotar", "preco", "cotar"):
            return self._start_quote(session, text)
        if _is_acknowledgement(t, text) and session.get("tags"):
            # Thanks/acknowledgement from a client who already went
            # through an attendance — thank back, don't restart.
            session.update(state="idle")
            return [text_msg(TEXTO_AGRADECIMENTO)], session
        if not text:
            session.update(state="idle")
            return [main_list_msg(TEXTO_0)], session
        # Ambiguous: short confirmation question (Texto 0.2).
        session.update(state="idle")
        return [main_list_msg(TEXTO_0_2)], session

    # -- quote start ---------------------------------------------------
    def _handle_ramo(self, session, text, interactive_id):
        mapping = {
            "ramo_nautico": "nautico", "ramo_auto": "auto",
            "ramo_residencial": "residencial", "ramo_saude": "saude",
            "ramo_vida": "vida", "ramo_empresarial": "empresarial",
            "ramo_outro": "outro",
        }
        t = norm(text or "")
        if not interactive_id and "duvida" in t:
            # "Tenho outra dúvida" na lista de ramos: é dúvida, não é
            # seguro de VIDA (substring "vida" em "duvida" — bug
            # reproduzido pelo Michel em 2026-12-11).
            session.update(state="duvida_menu", step=None)
            return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)], session
        branch = mapping.get(interactive_id) or _detect_branch(t)
        if branch == "nautico":
            return self._start_nautico(session, text)
        if branch == "auto":
            return self._start_auto(session, text)
        if branch in ("residencial", "saude", "vida", "empresarial", "outro"):
            return self._start_other_branch(session, branch, text)
        return [list_msg(TEXTO_2, "Ver seguros", RAMO_LIST)], session

    def _start_quote(self, session, text):
        t = norm(text or "")
        branch = _detect_branch(t)
        if branch == "nautico":
            return self._start_nautico(session, text)
        if branch == "auto":
            return self._start_auto(session, text)
        if branch in ("residencial", "saude", "vida", "empresarial", "outro"):
            return self._start_other_branch(session, branch, text)
        # Branch not clear yet: Texto 2 + 7-option list.
        session.update(state="awaiting_ramo")
        return [list_msg(TEXTO_2, "Ver seguros", RAMO_LIST)], session

    def _start_nautico(self, session, text):
        # v3 doc: Texto 3N intro ONLY, with [Vamos lá] [Voltar ao menu].
        # The first question (1 de 6, nome) comes only after "Vamos lá",
        # via _ask_nautico_next — which shows the LGPD notice first,
        # because nome is personal data. Never ask modelo (3 de 6) here:
        # it would show out of order and make "Vamos lá" meaningless.
        session.update(state="collecting", branch="nautico",
                       data=_extract_nautico(text))
        # Nome dado logo na primeira mensagem ("Boa tarde, meu nome é
        # João Silva, quero cotar..."): guarda-o já; a pergunta do nome
        # é saltada e a LGPD continua a aparecer antes de avançar.
        name = _extract_name_from_greeting(text)
        if name:
            session["data"]["nome"] = name
            session["first_name"] = first_name(name)
        session["step"] = "inicio_nautico"
        return [buttons_msg(TEXTO_3N, [
            ("vamos_la_nautico", "Vamos lá"),
            ("voltar_menu", "Voltar ao menu"),
        ])], session

    def _ask_nautico_next(self, session):
        d = session["data"]
        # Nome já dado na primeira mensagem: a LGPD continua obrigatória
        # antes de avançar, mesmo que a pergunta do nome seja saltada.
        if d.get("nome") and not session.get("lgpd_done"):
            session.update(state="awaiting_lgpd",
                           lgpd_pending=("nautico", "nome"))
            return [buttons_msg(TEXTO_0_1, [
                ("lgpd_sim", "Sim, continuar"),
                ("lgpd_nao", "Não, obrigado"),
            ])], session
        order = [
            ("nome", TEXTO_3N_1, True),
            ("fabricante", TEXTO_3N_2, False),
            ("modelo", TEXTO_3N_3, False),
            ("ano", TEXTO_3N_4, False),
            ("valor", TEXTO_3N_5, False),
            ("pernoite", TEXTO_3N_6, False),
        ]
        for key, question, is_personal in order:
            if not d.get(key):
                if is_personal and not session.get("lgpd_done"):
                    session.update(state="awaiting_lgpd",
                                   lgpd_pending=("nautico", key))
                    return [buttons_msg(TEXTO_0_1, [
                        ("lgpd_sim", "Sim, continuar"),
                        ("lgpd_nao", "Não, obrigado"),
                    ])], session
                session["step"] = key
                session["state"] = "collecting"
                if key == "fabricante":
                    return [buttons_msg(question, [
                        ("fab_seadoo", "Sea-Doo"),
                        ("fab_yamaha", "Yamaha"),
                        ("fab_outro", "Outro"),
                    ])], session
                return [text_msg(question)], session
        # All six collected -> summary (Texto 9N): only the 6 collected
        # data. Essor internal params are never shown to the client.
        session.update(state="awaiting_summary", step=None)
        summary = TEXTO_9N_TEMPLATE.format(
            primeiro_nome=first_name(d.get("nome")),
            nome=d["nome"], fabricante=d["fabricante"], modelo=d["modelo"],
            ano=d["ano"], valor=d["valor"], pernoite=d["pernoite"])
        return [buttons_msg(summary, [
            ("confirmar_enviar", "Confirmar e enviar"),
            ("corrigir", "Corrigir um dado"),
            ("cancelar", "Cancelar"),
        ])], session

    def _start_auto(self, session, text=None):
        # Dados já informados na 1ª mensagem são aproveitados, mas só
        # usados depois da LGPD (recusa limpa tudo — _handle_lgpd).
        session.update(state="collecting", branch="auto",
                       data=_extract_auto(text))
        # Nome dado logo na primeira mensagem: guarda-o já; a pergunta
        # do nome é saltada depois da LGPD.
        name = _extract_name_from_greeting(text)
        if name:
            session["data"]["nome"] = name
            session["first_name"] = first_name(name)
        # First Auto question asks for the name -> personal data -> LGPD first.
        session.update(state="awaiting_lgpd", lgpd_pending=("auto", "nome"))
        return [text_msg(TEXTO_3A), buttons_msg(TEXTO_0_1, [
            ("lgpd_sim", "Sim, continuar"),
            ("lgpd_nao", "Não, obrigado"),
        ])], session

    def _start_other_branch(self, session, branch, text=None):
        # Saúde: idades já informadas na 1ª mensagem são aproveitadas,
        # mas só usadas depois da LGPD (recusa limpa tudo).
        data = {}
        if branch == "saude":
            idades = _parse_idades_saude(text)
            if idades:
                data["idades"] = idades
        session.update(state="collecting", branch=branch, data=data)
        intro = {"residencial": TEXTO_3R, "saude": TEXTO_3S,
                 "vida": TEXTO_3V, "empresarial": TEXTO_3E,
                 "outro": TEXTO_3O}[branch]
        # These checklists start with personal data (nome/CEP) -> LGPD first,
        # except "outro", which is free text forwarded to a human.
        if branch == "outro":
            session["step"] = "descricao"
            return [text_msg(intro)], session
        session.update(state="awaiting_lgpd",
                       lgpd_pending=(branch, "inicio"))
        return [buttons_msg(TEXTO_0_1, [
            ("lgpd_sim", "Sim, continuar"),
            ("lgpd_nao", "Não, obrigado"),
        ])], session

    # -- LGPD ----------------------------------------------------------
    def _handle_lgpd(self, session, text, interactive_id):
        t = norm(text or "")
        if interactive_id == "lgpd_nao" or t in ("nao", "nao, obrigado"):
            # Sem consentimento, nada do que foi dito antes é guardado.
            session.update(state="done", lgpd_pending=None, data={},
                           pending=None)
            session.pop("pending", None)
            return [text_msg(TEXTO_10_1)], session
        if interactive_id == "lgpd_sim" or t in ("sim", "sim, continuar"):
            session["lgpd_done"] = True
            pending = session.get("lgpd_pending") or (None, None)
            branch, key = pending
            session["lgpd_pending"] = None
            if branch == "nautico":
                session.update(state="collecting")
                return self._ask_nautico_next(session)
            if branch == "auto":
                # Pergunta só o que falta, na ordem aprovada.
                session.update(state="collecting")
                return self._ask_auto_next(session), session
            if branch in ("residencial", "saude", "vida", "empresarial"):
                intro = {"residencial": TEXTO_3R, "saude": TEXTO_3S,
                         "vida": TEXTO_3V, "empresarial": TEXTO_3E}[branch]
                session.update(state="collecting", step="dados")
                return [text_msg(intro)], session
        # Unclear answer: repeat the LGPD question once.
        return [buttons_msg(TEXTO_0_1, [
            ("lgpd_sim", "Sim, continuar"),
            ("lgpd_nao", "Não, obrigado"),
        ])], session

    # -- collection ----------------------------------------------------
    def _handle_collect(self, session, text, interactive_id):
        # "Não sei / confirmo depois" nunca vira dado (Etapa 1.3),
        # exceto modelo do jetski (regra aprovada: fica registrado).
        if not interactive_id and text and _is_deferral(norm(text)):
            if not (session.get("branch") == "nautico"
                    and session.get("step") == "modelo"):
                return self._pause_quote_pending(session)
        branch = session.get("branch")
        if not interactive_id and text and branch in ("nautico", "auto"):
            # Vários dados numa mensagem só: aproveita os campos ainda
            # vazios (sem suposição, sem sobrescrever o já coletado).
            extra = (_extract_nautico(text) if branch == "nautico"
                     else _extract_auto(text))
            for k, v in extra.items():
                session["data"].setdefault(k, v)
        if not interactive_id and text and _is_doubt_during_quote(text):
            # Dúvida durante a cotação (Michel, 2026-12-11, substitui
            # Etapa 1.4): NÃO responde na hora nem transfere ao Michel.
            # Registra, avisa brevemente e continua a coleta na
            # pergunta atual — agilidade comercial, estrutura intacta.
            # Urgência/sinistro real já foi roteado antes (regra
            # aprovada) e nunca cai aqui. Não conta como falha de
            # entendimento nem perde dados/progresso.
            return self._register_doubt(session, text)
        if branch == "nautico":
            return self._collect_nautico(session, text, interactive_id)
        if branch == "auto":
            return self._collect_auto(session, text, interactive_id)
        return self._collect_other(session, text, interactive_id)

    def _register_doubt(self, session, text):
        """Registra dúvida feita durante a cotação e continua a coleta.
        As dúvidas ficam em session["duvidas_pendentes"] (visíveis no
        lead/sessão) e são citadas no fechamento após a confirmação.
        Se a cotação for cancelada ou ficar pendente, a lista NÃO é
        apagada: permanece na sessão para o Michel ver, sem envio
        externo automático."""
        session.setdefault("duvidas_pendentes", []).append(text.strip())
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"duvida-registrada"})
        ack = ("Anotado! 📝 Registrei sua dúvida e o Michel te "
               "esclarece junto com a apresentação do seguro. "
               "Vamos continuar rapidinho:")
        return [text_msg(ack)] + self._reask_current(session), session

    def _collect_nautico(self, session, text, interactive_id):
        step = session.get("step")
        d = session["data"]
        raw = (text or "").strip()

        if interactive_id == "vamos_la_nautico" or step == "inicio_nautico":
            # Intro confirmed (or free-text reply to the intro): advance
            # to the next missing datum in order — LGPD first when nome
            # is next, since nome is personal data.
            return self._ask_nautico_next(session)

        if interactive_id == "vou_enviar_agora":
            # "Vou enviar agora" means the client is ABOUT to type the
            # datum. It is not the datum itself: re-ask the current
            # question and wait for free text.
            return self._ask_nautico_next(session)

        if not interactive_id and _is_greeting_text(norm(raw)):
            # A greeting that carries the name ("Boa tarde, meu nome é
            # João Silva") answers the name question — use the name
            # instead of asking again or storing the greeting as a name.
            name = _extract_name_from_greeting(raw)
            if name and step == "nome":
                raw = name
            else:
                return self._not_understood(session, {
                    "nome": TEXTO_3N_1, "fabricante": TEXTO_3N_2,
                    "fabricante_outro": TEXTO_3N_2_OUTRO, "modelo": TEXTO_3N_3,
                    "ano": TEXTO_3N_4, "valor": TEXTO_3N_5,
                    "pernoite": TEXTO_3N_6}.get(step, TEXTO_3N_1))

        if step == "fabricante":
            if interactive_id == "fab_seadoo":
                d["fabricante"] = "Sea-Doo"
            elif interactive_id == "fab_yamaha":
                d["fabricante"] = "Yamaha"
            elif interactive_id == "fab_outro":
                session["step"] = "fabricante_outro"
                return [text_msg(TEXTO_3N_2_OUTRO)], session
            elif norm(raw) in ("sea-doo", "seadoo", "sea doo"):
                d["fabricante"] = "Sea-Doo"
            elif norm(raw) == "yamaha":
                d["fabricante"] = "Yamaha"
            elif raw:
                d["fabricante"] = raw
            else:
                return self._not_understood(session, TEXTO_3N_2)
        elif step == "fabricante_outro":
            if raw:
                d["fabricante"] = raw
            else:
                return self._not_understood(session, TEXTO_3N_2_OUTRO)
        elif step == "nome":
            # "Meu nome é João Silva" (no greeting): store the name,
            # not the whole sentence.
            name = _extract_name_from_greeting(raw) or raw
            if "," in name:
                first = name.split(",")[0].strip()
                if 2 <= len(first.split()) <= 4:
                    name = first
            if len(name.split()) >= 2:
                d["nome"] = name
                session["first_name"] = first_name(name)
            else:
                return self._missing(session, "nome completo do proprietário",
                                     "Ex.: Maria Silva Santos")
        elif step == "modelo":
            if raw:
                d["modelo"] = raw
                # Model may have been given with the manufacturer in the
                # same message; keep fabricante if already extracted.
            else:
                return self._missing(session, "modelo do jetski",
                                     "Ex.: GTI 130, GTX 170, RXP-X 300")
        elif step == "ano":
            if re.fullmatch(r"\d{4}", raw or "") and 1990 <= int(raw) <= \
                    (self.now or datetime.now(BR_TZ)).year + 1:
                d["ano"] = raw
            else:
                return self._not_understood(
                    session, TEXTO_3N_4 + "\n\nEscreva só o ano. Ex.: 2023.")
        elif step == "valor":
            val = _parse_valor(raw)
            if val:
                d["valor"] = f"{val:,}".replace(",", ".")
            else:
                return [text_msg(
                    "Só o valor, por favor. Ex.: 85000 ou oitenta mil.")], session
        elif step == "pernoite":
            cep = re.sub(r"[^\d]", "", raw or "")
            if len(cep) == 8:
                d["pernoite"] = f"CEP {cep[:5]}-{cep[5:]}"
            elif re.fullmatch(r"[\d\s-]+", raw or ""):
                # Só dígitos, mas não 8: um CEP incompleto, não um nome
                # de marina. Avisa que faltam dígitos em vez de guardar
                # um CEP errado como se fosse marina.
                return self._not_understood(
                    session, "Esse CEP parece incompleto — faltam dígitos. "
                             "Pode enviar o CEP completo com 8 dígitos "
                             "(ex.: 11270-075) ou o nome da marina?")
            elif raw:
                d["pernoite"] = raw  # marina name
            else:
                return self._missing(session, "CEP de pernoite ou nome da marina",
                                     "Ex.: 11270-075 ou Marina Fibramar")
        else:
            return self._ask_nautico_next(session)

        session["errors"] = 0
        return self._ask_nautico_next(session)

    def _collect_auto(self, session, text, interactive_id):
        step = session.get("step")
        d = session["data"]
        raw = (text or "").strip()
        # Perfil mínimo (2026-12-11): estado civil e condutores 18-25
        # entraram; placa primeiro; zero km + UF da nota fiscal depois
        # da identificação do carro.
        steps = ["nome", "cpf", "nascimento", "estado_civil", "cep",
                 "placa", "zero_km", "uso", "garagem", "condutores_18_25",
                 "seguro_atual"]
        questions = {"nome": TEXTO_3A_1, "cpf": TEXTO_3A_2,
                     "nascimento": TEXTO_3A_3,
                     "estado_civil": TEXTO_3A_ESTADO_CIVIL,
                     "cep": TEXTO_3A_4,
                     "placa": TEXTO_3A_5, "zero_km": TEXTO_3A_ZERO_KM,
                     "uf_nf": TEXTO_3A_UF_NF, "uso": TEXTO_3A_6,
                     "garagem": TEXTO_3A_7,
                     "condutores_18_25": TEXTO_3A_COND_18_25,
                     "seguro_atual": TEXTO_3A_7}

        if interactive_id == "vou_enviar_agora":
            # "Vou enviar agora" means the client is ABOUT to type the
            # datum. It is not the datum itself: re-ask the current
            # question and wait for free text.
            if step in questions or step in ("marca", "modelo_carro",
                                             "ano_carro"):
                return self._ask_auto_step(session, step), session
            return [text_msg("Pode me passar agora?")], session

        if not interactive_id and _is_greeting_text(norm(raw)):
            # A greeting that carries the name ("Boa tarde, meu nome é
            # João Silva") answers the name question — use the name
            # instead of asking again or storing the greeting as a name.
            name = _extract_name_from_greeting(raw)
            if name and step == "nome":
                raw = name
            else:
                q = questions.get(step) or "Pode me passar agora?"
                return self._not_understood(session, q)

        if step == "nome":
            # "Meu nome é João Silva" (no greeting): store the name,
            # not the whole sentence.
            name = _extract_name_from_greeting(raw) or raw
            if "," in name:
                first = name.split(",")[0].strip()
                if 2 <= len(first.split()) <= 4:
                    name = first
            if len(name.split()) >= 2:
                d["nome"] = name
                session["first_name"] = first_name(name)
            else:
                return self._missing(session, "nome completo",
                                     "Ex.: Maria Silva Santos")
        elif step == "cpf":
            digits = re.sub(r"[^\d]", "", raw or "")
            if len(digits) == 11 and _valid_cpf(digits):
                d["cpf"] = digits
            else:
                return self._not_understood(
                    session, TEXTO_3A_2 + "\n\nEscreva só os números. Ex.: 00000000000.")
        elif step == "nascimento":
            if re.fullmatch(r"\d{2}/\d{2}/\d{4}", raw or ""):
                d["nascimento"] = raw
            else:
                return self._not_understood(session, TEXTO_3A_3)
        elif step == "estado_civil":
            val = _parse_estado_civil(interactive_id, raw)
            if val:
                d["estado_civil"] = val
            else:
                return self._not_understood(session, TEXTO_3A_ESTADO_CIVIL)
        elif step == "cep":
            digits = re.sub(r"[^\d]", "", raw or "")
            if len(digits) == 8:
                d["cep"] = digits
            else:
                return self._not_understood(session, TEXTO_3A_4)
        elif step == "placa":
            if norm(raw) == "sem placa":
                d["placa"] = "SEM PLACA"
                back = self._maybe_back_to_summary(session)
                if back:
                    return back, session
                session["step"] = "marca"
                return [text_msg("Qual é a marca do carro?")], session
            if re.fullmatch(r"[A-Za-z]{3}\d{4}|[A-Za-z]{3}\d[A-Za-z]\d{2}",
                            (raw or "").replace("-", "").replace(" ", "")):
                d["placa"] = raw.upper()
            else:
                return self._not_understood(session, TEXTO_3A_5)
        elif step in ("marca", "modelo_carro", "ano_carro"):
            if raw:
                d[step] = raw
                back = self._maybe_back_to_summary(session)
                if back:
                    return back, session
                return self._ask_auto_next(session), session
            return self._missing(session, "marca, modelo e ano do carro",
                                 "Ex.: Toyota Corolla 2022")
        elif step == "zero_km":
            val = _parse_sim_nao(interactive_id, raw, "zero")
            if val is None:
                return self._not_understood(session, TEXTO_3A_ZERO_KM)
            d["zero_km"] = val
            session["errors"] = 0
            if val == "Sim":
                # Zero km: o Teleport exige a UF da nota fiscal.
                session["step"] = "uf_nf"
                return [text_msg(TEXTO_3A_UF_NF)], session
            d.pop("uf_nf", None)
            back = self._maybe_back_to_summary(session)
            if back:
                return back, session
            return self._ask_auto_next(session), session
        elif step == "uf_nf":
            uf = (raw or "").strip().upper()
            if uf in _UFS:
                d["uf_nf"] = uf
                session["errors"] = 0
                back = self._maybe_back_to_summary(session)
                if back:
                    return back, session
                return self._ask_auto_next(session), session
            return self._not_understood(session, TEXTO_3A_UF_NF)
        elif step == "uso":
            mapping = {"uso_particular": "Particular",
                       "uso_trabalho": "Trabalho",
                       "uso_app": "Aplicativo / Entrega"}
            val = mapping.get(interactive_id) or raw
            if val:
                d["uso"] = val
                back = self._maybe_back_to_summary(session)
                if back:
                    return back, session
                return self._ask_auto_next(session), session
            return self._not_understood(session, TEXTO_3A_6)
        elif step == "garagem":
            if interactive_id in ("garagem_sim", "garagem_nao") or norm(raw) in ("sim", "nao"):
                d["garagem"] = "Sim" if interactive_id == "garagem_sim" or norm(raw) == "sim" else "Não"
                back = self._maybe_back_to_summary(session)
                if back:
                    return back, session
                return self._ask_auto_next(session), session
            return self._not_understood(session, TEXTO_3A_7)
        elif step == "condutores_18_25":
            val = _parse_sim_nao(interactive_id, raw, "cond1825")
            if val is None:
                return self._not_understood(session, TEXTO_3A_COND_18_25)
            d["condutores_18_25"] = val
        elif step == "seguro_atual":
            if interactive_id == "seg_renovacao":
                d["seguro_atual"] = "Renovação"
            elif interactive_id == "seg_novo":
                d["seguro_atual"] = "Seguro novo"
            elif raw:
                d["seguro_atual"] = raw
            else:
                return self._not_understood(session, TEXTO_3A_7)
        else:
            session["step"] = "nome"
            return [text_msg(TEXTO_3A_1)], session

        # advance to next missing step (approved order preserved)
        session["errors"] = 0
        back = self._maybe_back_to_summary(session)
        if back:
            return back, session
        return self._ask_auto_next(session), session

    def _collect_other(self, session, text, interactive_id):
        branch = session.get("branch")
        raw = (text or "").strip()
        if branch == "outro":
            if raw:
                session["data"]["descricao"] = raw
                session.update(state="paused", paused="michel",
                               paused_at=session["last_message_at"])
                session["tags"] = sorted(set(session.get("tags", []))
                                         | {"outro-ramo", "encaminhado-michel"})
                return [text_msg(
                    "Obrigado! Já passei sua solicitação para a nossa equipe, "
                    "que vai te responder por aqui.")], session
            return self._not_understood(session, TEXTO_3O)
        if branch == "saude" and session.get("step") == "idades_saude":
            idades = _parse_idades_saude(raw, dedicated=True)
            if idades:
                session["data"]["idades"] = idades
                session["errors"] = 0
                return self._summary(session)
            return [text_msg(
                "Não consegui identificar as idades. Me passa a idade "
                "de cada pessoa que vai entrar no plano, por favor.\n\n"
                "Ex.: eu 43, esposa 40, filhos 7 e 5 — ou 43, 40, 7, 5."
            )], session
        if raw:
            session["data"]["resposta"] = raw
            session["data"]["campos"] = raw
            if branch == "saude":
                # Idade de TODAS as pessoas do plano (Michel,
                # 2026-12-11): aproveita as já informadas (1ª
                # mensagem ou checklist); faltando, pergunta só
                # isso, sem alongar o restante do questionário.
                idades = _parse_idades_saude(raw)
                if idades:
                    session["data"]["idades"] = idades
                elif not session["data"].get("idades"):
                    session.update(state="collecting",
                                   step="idades_saude")
                    return [text_msg(TEXTO_3S_IDADES)], session
            return self._summary(session)
        return self._not_understood(session, {
            "residencial": TEXTO_3R, "saude": TEXTO_3S,
            "vida": TEXTO_3V, "empresarial": TEXTO_3E}[branch])

    # -- summary / confirmation ---------------------------------------
    def _summary(self, session):
        session.pop("correcting", None)
        branch = session.get("branch")
        d = session["data"]
        if branch == "nautico":
            return self._ask_nautico_next(session)
        labels = {
            "residencial": "RESIDENCIAL", "saude": "SAÚDE", "vida": "VIDA",
            "empresarial": "EMPRESARIAL", "auto": "AUTO",
        }
        if branch == "auto":
            linhas = "\n".join(
                f"• {k}: {v}" for k, v in [
                    ("Nome", d.get("nome")), ("CPF", d.get("cpf")),
                    ("Nascimento", d.get("nascimento")),
                    ("Estado civil", d.get("estado_civil")),
                    ("CEP", d.get("cep")),
                    ("Placa", d.get("placa")),
                    ("Marca", d.get("marca")),
                    ("Modelo", d.get("modelo_carro")),
                    ("Ano", d.get("ano_carro")),
                    ("Zero km", d.get("zero_km")),
                    ("UF da nota fiscal", d.get("uf_nf")),
                    ("Uso", d.get("uso")),
                    ("Garagem", d.get("garagem")),
                    ("Condutores 18 a 25 em casa",
                     d.get("condutores_18_25")),
                    ("Seguro atual", d.get("seguro_atual")),
                ] if v)
        elif branch == "saude":
            linhas = f"• Dados informados: {d.get('resposta', '')}"
            if d.get("idades"):
                linhas += ("\n• Idades de todos no plano: "
                           + ", ".join(str(i) for i in d["idades"]))
        else:
            linhas = f"• Dados informados: {d.get('resposta', '')}"
        session.update(state="awaiting_summary", step=None)
        summary = TEXTO_9_TEMPLATE.format(
            primeiro_nome=first_name(d.get("nome")),
            ramo=labels.get(branch, branch or "").upper(), linhas=linhas)
        return [buttons_msg(summary, [
            ("confirmar_enviar", "Confirmar e enviar"),
            ("corrigir", "Corrigir um dado"),
            ("cancelar", "Cancelar"),
        ])], session

    def _handle_summary(self, session, text, interactive_id):
        if not interactive_id and text and _is_doubt_during_quote(text):
            return self._register_doubt(session, text)
        if interactive_id == "confirmar_enviar" or norm(text or "") in (
                "confirmar", "confirmar e enviar"):
            # Quote confirmed. Before closing, ask once who referred the
            # client — only when they have not said so already. It is
            # optional and never blocks the quote.
            if not session.get("indicacao") and not session.get("indicacao_asked"):
                session.update(state="awaiting_indicacao", step=None,
                               indicacao_asked=True)
                return [buttons_msg(TEXTO_INDICACAO, [
                    ("indicacao_pular", "Prefiro não dizer"),
                ])], session
            return self._finish_quote(session)
        if interactive_id == "corrigir" or norm(text or "") == "corrigir um dado":
            session.update(state="awaiting_correction")
            fields = list(session["data"].keys())
            return [text_msg(
                "Qual dado você quer corrigir? Escreva o nome do dado "
                f"(ex.: {', '.join(fields)}).")], session
        if interactive_id == "cancelar" or norm(text or "") == "cancelar":
            session.update(state="done", step=None)
            return [text_msg(TEXTO_CANCELAR)], session
        return [buttons_msg("Está tudo correto?", [
            ("confirmar_enviar", "Confirmar e enviar"),
            ("corrigir", "Corrigir um dado"),
            ("cancelar", "Cancelar")])], session

    def _finish_quote(self, session):
        session.update(state="done", step=None)
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"cotacao-solicitada"})
        # Inside business hours -> Texto 10, outside -> Texto 10F.
        # Textos aprovados intactos; dúvidas registradas durante a
        # cotação são acrescentadas depois, nunca substituindo.
        out = [text_msg(TEXTO_10 if in_business_hours(self.now)
                        else TEXTO_10F)]
        duvidas = session.get("duvidas_pendentes") or []
        if duvidas:
            if len(duvidas) == 1:
                out.append(text_msg(
                    "Pronto! Já temos todas as informações para preparar "
                    "sua cotação. Registrei também sua dúvida e vou "
                    "encaminhá-la ao Michel, para que ele possa te "
                    "esclarecer junto com a apresentação do seguro."))
            else:
                out.append(text_msg(
                    "Pronto! Já temos todas as informações para preparar "
                    "sua cotação. Registrei também suas dúvidas e vou "
                    "encaminhá-las ao Michel, para que ele possa te "
                    "esclarecer junto com a apresentação do seguro."))
        return out, session

    def _handle_indicacao(self, session, text, interactive_id):
        if not interactive_id and text and _is_doubt_during_quote(text):
            return self._register_doubt(session, text)
        raw = (text or "").strip()
        if interactive_id == "indicacao_pular" or norm(raw) in (
                "pular", "prefiro nao dizer", "nao dizer", "nao sei"):
            session["indicacao"] = None
            return self._finish_quote(session)
        if raw:
            session["indicacao"] = raw
            return self._finish_quote(session)
        return [buttons_msg(TEXTO_INDICACAO, [
            ("indicacao_pular", "Prefiro não dizer"),
        ])], session

    def _handle_correction(self, session, text, interactive_id):
        raw = norm(text or "")
        d = session["data"]
        branch = session.get("branch")
        # Saúde: corrigir as idades re-pergunta só esse dado, sem
        # repetir o checklist inteiro.
        if branch == "saude" and "idade" in raw:
            d.pop("idades", None)
            session.update(state="collecting", step="idades_saude")
            return [text_msg(TEXTO_3S_IDADES)], session
        # Other branches collect a single free-text answer: any correction
        # re-asks the whole checklist (the "datum" is the whole answer).
        if branch in ("residencial", "saude", "vida", "empresarial"):
            d.pop("resposta", None)
            d.pop("campos", None)
            d.pop("idades", None)
            session.update(state="collecting", step="dados")
            intro = {"residencial": TEXTO_3R, "saude": TEXTO_3S,
                     "vida": TEXTO_3V, "empresarial": TEXTO_3E}[branch]
            return [text_msg(intro)], session
        # Find which field the client wants to correct. Aliases cover
        # how clients actually name the datum ("estado civil", "zero
        # km", "condutores") versus the internal key.
        aliases = {
            "estado_civil": ("estado civil", "casado", "solteiro"),
            "condutores_18_25": ("condutores", "18 a 25", "18-25",
                                 "jovem", "filho"),
            "zero_km": ("zero km", "zero", "0 km"),
            "uf_nf": ("uf", "nota fiscal", "estado da nota"),
            "seguro_atual": ("seguro atual", "renovacao"),
            "modelo_carro": ("modelo",),
            "ano_carro": ("ano",),
        }
        for key in list(d.keys()):
            names = (key, norm(key).replace("_", " ")) + aliases.get(key, ())
            if raw and any(n and (n in raw or raw in n) for n in names):
                d.pop(key, None)
                session.update(state="collecting")
                if branch == "nautico":
                    return self._ask_nautico_next(session)
                if branch == "auto":
                    # Re-ask ONLY that datum; once it is answered and the
                    # quote is complete again, _collect_auto returns to
                    # the updated summary (doc: "pedir só aquele de novo
                    # e mostrar o resumo atualizado").
                    session["correcting"] = True
                    session["step"] = key
                    return self._ask_auto_step(session, key), session
                return self._summary(session)
        return [text_msg(
            "Não encontrei esse dado. Escreva o nome do dado que você quer "
            "corrigir.")], session

    def _ask_auto_step(self, session, step):
        """Ask one Auto datum (next question or single-field correction)."""
        if step == "estado_civil":
            return [list_msg(TEXTO_3A_ESTADO_CIVIL, "Escolher",
                             ESTADO_CIVIL_LIST)]
        if step == "zero_km":
            return [buttons_msg(TEXTO_3A_ZERO_KM, [
                ("zero_sim", "Sim, zero km"), ("zero_nao", "Não")])]
        if step == "condutores_18_25":
            return [buttons_msg(TEXTO_3A_COND_18_25, [
                ("cond1825_sim", "Sim"), ("cond1825_nao", "Não")])]
        if step == "uso":
            return [buttons_msg(TEXTO_3A_6, [
                ("uso_particular", "Particular"),
                ("uso_trabalho", "Trabalho"),
                ("uso_app", "Aplicativo / Entrega"),
            ])]
        if step == "garagem":
            return [buttons_msg(
                "O carro fica em garagem fechada à noite?", [
                    ("garagem_sim", "Sim"), ("garagem_nao", "Não")])]
        if step == "seguro_atual":
            return [buttons_msg("Você já tem seguro auto hoje?", [
                ("seg_renovacao", "Sim, renovação"),
                ("seg_novo", "Não, seguro novo")])]
        prompts = {"nome": TEXTO_3A_1, "cpf": TEXTO_3A_2,
                   "nascimento": TEXTO_3A_3, "cep": TEXTO_3A_4,
                   "placa": TEXTO_3A_5, "uf_nf": TEXTO_3A_UF_NF,
                   "marca": "Qual é a marca do carro?",
                   "modelo_carro": "Qual é o modelo completo do carro?",
                   "ano_carro": "Qual é o ano / modelo do carro?"}
        return [text_msg(prompts.get(step, TEXTO_3A_1))]


    def _ask_auto_next(self, session):
        """Próxima pergunta auto faltante, na ordem aprovada do
        questionário (dados já informados não são reperguntados)."""
        d = session["data"]
        order = ["nome", "cpf", "nascimento", "estado_civil", "cep",
                 "placa", "zero_km", "uso", "garagem",
                 "condutores_18_25", "seguro_atual"]
        for key in order:
            if key == "placa" and d.get("placa") == "SEM PLACA":
                for sub in ("marca", "modelo_carro", "ano_carro"):
                    if not d.get(sub):
                        session["step"] = sub
                        return self._ask_auto_step(session, sub)
                continue
            if not d.get(key):
                session["step"] = key
                return self._ask_auto_step(session, key)
            if key == "zero_km" and d.get("zero_km") == "Sim" \
                    and not d.get("uf_nf"):
                session["step"] = "uf_nf"
                return self._ask_auto_step(session, "uf_nf")
        out, _ = self._summary(session)
        return out

    def _maybe_back_to_summary(self, session):
        """During a correction, return to the updated summary as soon as
        the quote is complete again; otherwise None (keep collecting).
        This is what makes the SEM PLACA chain work when correcting the
        plate: marca/modelo/ano are still asked before the summary."""
        if not session.get("correcting"):
            return None
        if _auto_complete(session["data"]):
            session.pop("correcting", None)
            out, _ = self._summary(session)
            return out
        return None

    # -- dúvidas --------------------------------------------------------
    def _faq_answer(self, session, answer):
        # Navegação pós-FAQ (Michel, 2026-12-11): depois da resposta o
        # cliente precisa conseguir voltar — outra dúvida, cotação ou
        # menu principal. MENU/VOLTAR digitado também funciona (atalho
        # global no handle()).
        session.update(state="duvida_resolveu")
        return [text_msg(answer),
                buttons_msg(TEXTO_4_8, [
                    ("outra_duvida", "Tenho outra dúvida"),
                    ("quero_cotacao", "Fazer cotação"),
                    ("voltar_menu", "Menu principal")])], session

    def _handle_duvida_menu(self, session, text, interactive_id):
        mapping = {
            "duvida_como_funciona": TEXTO_4_1,
            "duvida_nautico": TEXTO_FAQ_NAUTICO_APRESENTACAO,
            "duvida_pagamento": TEXTO_4_3,
        }
        if interactive_id in mapping:
            return self._faq_answer(session, mapping[interactive_id])
        if interactive_id == "duvida_outra":
            session.update(state="duvida_free")
            return [text_msg(TEXTO_4_6)], session
        t = norm(text or "")
        if "como funciona" in t:
            return self._handle_duvida_menu(session, None, "duvida_como_funciona")
        if "documento" in t:
            # Sem item genérico de documentos (Michel, 2026-12-11):
            # cada ramo pede uma coisa — encaminha ao Michel.
            session.update(state="duvida_free")
            return self._handle_duvida_free(session, text, interactive_id)
        if "pagamento" in t or "parcelamento" in t:
            return self._handle_duvida_menu(session, None, "duvida_pagamento")
        if t:
            # The client already wrote the doubt: treat it as the doubt
            # (Texto 4.7 + Michel) instead of asking them to write it
            # again — unless they only said they HAVE a doubt.
            if t in ("tenho uma duvida", "uma duvida", "duvida",
                     "pergunta", "ajuda", "preciso de ajuda"):
                session.update(state="duvida_free")
                return [text_msg(TEXTO_4_6)], session
            session.update(state="duvida_free")
            return self._handle_duvida_free(session, text, interactive_id)
        return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)], session

    def _handle_duvida_free(self, session, text, interactive_id):
        # FAQ náutico/Essor validado pelo Michel (2026-12-11) responde
        # na hora, no jeito dele. Dúvida específica fora do FAQ vai
        # para o Michel (Texto 4.7) — nunca inventar resposta.
        raw = (text or "").strip()
        if not raw:
            return [text_msg(TEXTO_4_6)], session
        faq = _faq_nautico(norm(raw))
        if faq == "sinistro":
            # Sinistro: sempre o Michel, e nunca o 0800 da Essor
            # (não funciona).
            session.update(state="paused", paused="michel",
                           paused_at=session["last_message_at"])
            session["tags"] = sorted(set(session.get("tags", []))
                                     | {"assistencia-sinistro",
                                        "encaminhado-michel"})
            session["data"]["duvida"] = raw
            return [text_msg(TEXTO_FAQ_NAUTICO_SINISTRO)], session
        if faq:
            return self._faq_answer(session, faq)
        session.update(state="paused", paused="michel",
                       paused_at=session["last_message_at"])
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"encaminhado-michel"})
        session["data"]["duvida"] = raw
        return [buttons_msg(TEXTO_4_7, [
            ("aguardar_michel", "Aguardar o Michel")])], session

    # -- "resolveu?" after a FAQ answer --------------------------------
    def handle_resolveu(self, session, text, interactive_id):
        if interactive_id == "resolveu_sim":
            session.update(state="done")
            return [text_msg(TEXTO_10_1)], session
        if interactive_id == "falar_michel":
            return self._to_michel(session)
        if interactive_id == "quero_cotacao":
            # Botão sem ramo: NUNCA inferir ramo do título do botão nem
            # do texto anterior — mostra a lista de ramos (Texto 2).
            return self._start_quote(session, None)
        t = norm(text or "")
        if interactive_id == "outra_duvida" or "duvida" in t:
            session.update(state="duvida_menu", step=None)
            return [list_msg(TEXTO_4, "Ver dúvidas", DUVIDA_LIST)], session
        if _is_quote_intent(t) or t in ("cotacao", "fazer cotacao",
                                        "quero cotacao"):
            return self._start_quote(session, text)
        if t in ("sim", "sim, obrigado", "obrigado", "obrigada"):
            session.update(state="done")
            return [text_msg(TEXTO_10_1)], session
        return [buttons_msg(TEXTO_4_8, [
            ("outra_duvida", "Tenho outra dúvida"),
            ("quero_cotacao", "Fazer cotação"),
            ("voltar_menu", "Menu principal")])], session

    # -- Já sou cliente --------------------------------------------------
    def _handle_ja_sou_menu(self, session, text, interactive_id):
        if interactive_id == "ja_assistencia":
            session.update(state="paused", paused="michel",
                           paused_at=session["last_message_at"])
            session["tags"] = sorted(set(session.get("tags", []))
                                     | {"assistencia-sinistro",
                                        "encaminhado-michel"})
            return [text_msg(TEXTO_5_1)], session
        if interactive_id == "ja_boleto":
            session.update(state="ja_sou_collect", step="boleto")
            return [text_msg(TEXTO_5_2)], session
        if interactive_id == "ja_renovacao":
            session.update(state="ja_sou_collect", step="renovacao")
            return [text_msg(TEXTO_5_3)], session
        if interactive_id == "ja_michel":
            return self._to_michel(session)
        if interactive_id == "ja_outro":
            session.update(state="ja_sou_collect", step="outro")
            return [text_msg(TEXTO_5_5)], session
        t = norm(text or "")
        if "sinistro" in t or "assistencia" in t:
            return self._handle_ja_sou_menu(session, None, "ja_assistencia")
        if "boleto" in t or "segunda via" in t:
            return self._handle_ja_sou_menu(session, None, "ja_boleto")
        if "renovacao" in t:
            return self._handle_ja_sou_menu(session, None, "ja_renovacao")
        if "falar com o michel" in t:
            return self._to_michel(session)
        if t:
            session.update(state="ja_sou_collect", step="outro")
            return [text_msg(TEXTO_5_5)], session
        return [list_msg(TEXTO_5, "Escolher", JA_SOU_LIST)], session

    def _handle_ja_sou_collect(self, session, text, interactive_id):
        raw = (text or "").strip()
        if not raw:
            return [text_msg(TEXTO_5_5)], session
        session["data"]["pedido"] = raw
        session["data"]["tipo_pedido"] = session.get("step")
        # The reply usually starts with the client's name ("Maria Teste, ...").
        # Only trust that pattern when a comma separates name from request:
        # without one, the whole free text ("Quero alterar...") is not a name.
        first_part = raw.split(",")[0].strip()
        if "," in raw and 2 <= len(first_part.split()) <= 4:
            session["data"]["nome"] = first_part
            session["first_name"] = first_name(first_part)
        session.update(state="paused", paused="michel",
                       paused_at=session["last_message_at"])
        session["tags"] = sorted(set(session.get("tags", []))
                                 | {"ja-sou-cliente", "encaminhado-michel"})
        name = session["data"].get("nome") or session.get("first_name") or "você"
        return [text_msg(TEXTO_5_6_TEMPLATE.format(
            primeiro_nome=first_name(name)))], session

    # -- errors / missing data -------------------------------------------
    def _not_understood(self, session, retry_question):
        session["errors"] = session.get("errors", 0) + 1
        if session["errors"] >= 2:
            session["errors"] = 0
            out = [text_msg(TEXTO_13_1)]
            more, session = self._to_michel(session)
            return out + more, session
        return [text_msg(TEXTO_13), text_msg(retry_question)], session

    def _missing(self, session, dado, exemplo):
        # Missing required data is NOT an error: Texto 14, ask again.
        return [buttons_msg(
            TEXTO_14_TEMPLATE.format(dado_em_falta=dado,
                                     exemplo_do_dado=exemplo), [
                ("vou_enviar_agora", "Vou enviar agora"),
                ("voltar_menu", "Voltar ao menu")])], session


# ---------------------------------------------------------------- intent

_GREETING_PHRASES = ("bom dia", "boa tarde", "boa noite",
                     "tudo bem", "td bem")
_GREETING_WORD_RE = re.compile(r"oi+|ola+|opa+|hey+|alo+|eai|salve|fala")


def _is_greeting_text(t):
    """A greeting anywhere in the message — 'oi', 'boa tarde Michel',
    'Michel boa tarde tudo bem?', 'Olá Michel td bem?'. However the
    client addresses Michel, a greeting is never a valid answer to a
    data question. Whole words only, so 'noite' does not match 'oi'
    and 'Marina Boa Vista' does not match 'boa tarde'."""
    t = t or ""
    if any(p in t for p in _GREETING_PHRASES):
        return True
    return any(_GREETING_WORD_RE.fullmatch(w)
               for w in re.findall(r"[a-z]+", t))


_NAME_FROM_GREETING_RE = re.compile(
    r"(?i:(?:meu nome\s+(?:é|e)|me chamo|sou\s+(?:o|a)|aqui\s+(?:é|e)\s*(?:o|a)?))\s+"
    r"([A-ZÀ-Ú][a-zà-ú]+(?:\s+(?:da|de|do|dos|das)\s+[A-ZÀ-Ú][a-zà-ú]+|\s+[A-ZÀ-Ú][a-zà-ú]+){1,3})")


def _extract_name_from_greeting(text):
    """Name given inside a greeting: 'Boa tarde, meu nome é João Silva',
    'Oi, sou o Carlos Teste', 'Aqui é a Maria Souza'. Returns the name
    or None. Requires capitalised words so the name boundary is clear —
    an all-lowercase 'meu nome é joão silva' is not extracted."""
    m = _NAME_FROM_GREETING_RE.search(text or "")
    if not m:
        return None
    name = m.group(1).strip()
    return name if len(name.split()) >= 2 else None


def _auto_complete(d):
    """All Auto fields needed for a summary (doc: 'Placa ou
    marca/modelo/ano'). Used after a correction: once the re-asked datum
    is answered and the quote is complete again, show the summary."""
    base = all(d.get(k) for k in ("nome", "cpf", "nascimento",
                                  "estado_civil", "cep", "zero_km",
                                  "uso", "garagem", "condutores_18_25",
                                  "seguro_atual"))
    if d.get("zero_km") == "Sim" and not d.get("uf_nf"):
        return False
    placa = d.get("placa")
    car = (placa and placa != "SEM PLACA") or all(
        d.get(k) for k in ("marca", "modelo_carro", "ano_carro"))
    return bool(base and car)


_UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT",
    "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO",
    "RR", "SC", "SP", "SE", "TO",
}


def _parse_estado_civil(interactive_id, raw):
    """Estado civil do condutor principal (perfil mínimo: Tokio,
    Allianz, Mapfre, Suhai e grupo Porto pedem). Button/list id or
    typed text -> canonical value, else None."""
    mapping = {"ec_casado": "Casado / União estável",
               "ec_solteiro": "Solteiro(a)",
               "ec_divorciado": "Divorciado(a) / Separado(a)",
               "ec_viuvo": "Viúvo(a)"}
    if interactive_id in mapping:
        return mapping[interactive_id]
    t = norm(raw or "")
    if "casad" in t or "uniao" in t:
        return mapping["ec_casado"]
    if "solteir" in t:
        return mapping["ec_solteiro"]
    if "divorciad" in t or "separad" in t:
        return mapping["ec_divorciado"]
    if "viuv" in t:
        return mapping["ec_viuvo"]
    return None


def _parse_sim_nao(interactive_id, raw, prefix):
    """Sim/Não from a button id ('<prefix>_sim'/'<prefix>_nao') or
    typed text. Returns 'Sim', 'Não' or None."""
    if interactive_id == f"{prefix}_sim":
        return "Sim"
    if interactive_id == f"{prefix}_nao":
        return "Não"
    t = norm(raw or "")
    if t in ("sim", "s", "yes") or t.startswith("sim"):
        return "Sim"
    if t in ("nao", "n", "no") or t.startswith("nao"):
        return "Não"
    return None


def _valid_cpf(digits):
    """CPF check digits (doc: 11 digits, with check digit). Rejects
    all-same-digit sequences too."""
    if len(digits) != 11 or len(set(digits)) == 1:
        return False

    def _check(digs, weights):
        total = sum(int(d) * w for d, w in zip(digs, weights))
        r = (total * 10) % 11
        return 0 if r == 10 else r

    d = [int(c) for c in digits]
    if _check(d[:9], range(10, 1, -1)) != d[9]:
        return False
    return _check(d[:10], range(11, 1, -1)) == d[10]


def _parse_valor(raw):
    """Brazilian money input -> integer reais. Handles '90 mil' (= 90000),
    'R$ 85.000', '85.000,00', plain '85000' and values written out in
    Portuguese ('oitenta mil' = 80000)."""
    t = norm(raw or "").replace("r$", "").strip()
    if not t:
        return None
    if re.search(r"[a-z]", t) and not re.search(r"\d", t):
        # No digits at all: try number words ("oitenta mil").
        val = _parse_valor_extenso(t)
        if val:
            return val
    mult = 1
    if "mil" in t:
        mult = 1000
        t = t.replace("mil", "").strip()
    t = re.sub(r"[^\d.,]", "", t)
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(".", "")
    try:
        val = float(t) * mult
    except ValueError:
        return None
    return int(val) if val > 0 else None


_NUM_WORDS = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3,
    "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9,
    "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14,
    "catorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17,
    "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30,
    "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
    "oitenta": 80, "noventa": 90, "cem": 100, "cento": 100,
    "duzentos": 200, "trezentos": 300, "quatrocentos": 400,
    "quinhentos": 500, "seiscentos": 600, "setecentos": 700,
    "oitocentos": 800, "novecentos": 900,
}


def _parse_valor_extenso(t):
    """Portuguese number words -> integer reais. 'oitenta mil' -> 80000,
    'noventa e cinco mil e quinhentos' -> 95500, 'um milhao' -> 1000000.
    Returns None when the text is not a number."""
    words = [w for w in re.findall(r"[a-z]+", t)
             if w not in ("e", "reais", "real", "de")]
    if not words:
        return None
    if any(w not in _NUM_WORDS and w not in (
            "mil", "milhao", "milhoes", "bilhao", "bilhoes") for w in words):
        return None
    total, current = 0, 0
    for w in words:
        if w in _NUM_WORDS:
            current += _NUM_WORDS[w]
        elif w == "mil":
            total += (current or 1) * 1000
            current = 0
        elif w in ("milhao", "milhoes"):
            total += (current or 1) * 1_000_000
            current = 0
        elif w in ("bilhao", "bilhoes"):
            total += (current or 1) * 1_000_000_000
            current = 0
    total += current
    return total if total > 0 else None


def _is_hours_question(t):
    """'qual o horário de funcionamento?', 'até que horas atendem?'."""
    return any(k in t for k in (
        "horario", "funcionamento", "que horas", "aberto"))


def _extract_indicacao(text):
    """Referrer name when the client says who referred them, e.g.
    'o João me indicou', 'fui indicado pelo João'."""
    raw = text or ""
    m = re.search(r"\b([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)?)"
                  r"\s+me indicou\b", raw)
    if m:
        return m.group(1)
    m = re.search(r"\bindicad[oa]\s+pel[oa]\s+"
                  r"([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)?)\b", raw)
    if m:
        return m.group(1)
    return None


def _is_greeting_only(t):
    # A greeting, with nothing else in it — however the client addresses
    # Michel ("bom dia michel", "michel boa tarde tudo bem?",
    # "ola michel td bem?", just "michel") or a self-introduction
    # ("boa tarde, meu nome é João Silva"). Intent words (quote, dúvida,
    # já sou cliente, pessoal) are checked before this in _handle_first,
    # so a greeting that also carries an intent never reaches here.
    if t in ("me indicaram seu contato", "me indicaram", "indicacao") \
            or t.startswith("me indicaram"):
        return True
    if _is_greeting_text(t):
        return True
    words = re.findall(r"[a-z]+", t or "")
    return "michel" in words and len(words) <= 6


_ACK_PHRASES = ("fico no aguardo", "muito obrigado", "muito obrigada",
                "ta bom", "tudo certo", "combinado")
_ACK_WORDS = {"ok", "obrigado", "obrigada", "valeu", "perfeito",
              "beleza", "blz", "aguardo", "certo", "show", "top",
              "fechado", "otimo", "maravilha", "legal", "agradeco",
              "entendi"}


def _is_acknowledgement(t, raw):
    """A simple confirmation/thanks after finishing — 'Ok, fico no
    aguardo', 'Obrigado!', '👍'. Short, no question, no doubt words."""
    raw = raw or ""
    if "?" in raw or "duvida" in t:
        return False
    words = re.findall(r"[a-z]+", t or "")
    if len(words) > 6:
        return False
    if any(p in t for p in _ACK_PHRASES):
        return True
    if any(w in _ACK_WORDS for w in words):
        return True
    return not words and any(e in raw for e in ("👍", "🙏", "👏"))


def _is_doubt(t, raw):
    """A doubt/question after finishing — goes to the dúvidas menu.
    Quote intent is not a doubt; it routes as a new quote."""
    if _is_quote_intent(t):
        return False
    return "duvida" in t or "?" in (raw or "")


def _is_quote_intent(t):
    return any(k in t for k in (
        "cotar", "cotacao", "quero um seguro", "quero o seguro",
        "seguro do meu", "seguro da minha", "seguro para",
        "quanto custa", "quanto fica",
        "sea-doo", "seadoo", "jetski", "jet ski", "embarcacao",
        "seguro auto", "seguro residencial", "seguro de saude",
        "plano de saude",
        "seguro de vida", "seguro empresarial"))


def _detect_branch(t):
    # Palavra inteira, nunca substring: "duvida" contém "vida" e
    # "casado" contém "casa" — substring assumia ramo sem o cliente
    # escolher (bug 2026-12-11: "Tenho outra dúvida" caiu em vida).
    def has(*words):
        return any(re.search(r"\b" + re.escape(w) + r"\b", t or "")
                   for w in words)
    if has("sea-doo", "seadoo", "jetski", "jet ski", "nautico",
           "embarcacao", "lancha"):
        return "nautico"
    if has("auto", "carro"):
        return "auto"
    if has("residencial", "imovel", "casa", "apartamento"):
        return "residencial"
    if has("saude", "plano de saude"):
        return "saude"
    if has("vida"):
        return "vida"
    if has("empresarial", "empresa"):
        return "empresarial"
    # No recognised branch: return None so the caller shows the branch
    # list (Texto 2). Never guess "outro" here — a bare "fazer cotação"
    # or "quero cotar" has no branch in it, and "outro" is a list choice
    # the client picks, not a fallback for an unclear request.
    return None


def _extract_nautico(text):
    """Dados náuticos já informados em texto livre: fabricante, modelo,
    ano, valor e pernoite (Etapa 1.5). Só padrões inequívocos — sem
    suposição; ambiguidade continua sendo perguntada."""
    d = {}
    raw = text or ""
    t = norm(raw)
    if "sea-doo" in t or "seadoo" in t or "sea doo" in t:
        d["fabricante"] = "Sea-Doo"
    elif "yamaha" in t:
        d["fabricante"] = "Yamaha"
    m = re.search(r"\b(gtx|gti|rxp[-\s]?x|fish pro|spark|wake)\s?(\d{3})?\b", t)
    if m:
        model = m.group(0).strip().upper().replace(" ", "")
        model = re.sub(r"(GTX|GTI|RXP-X|RXPX)", r"\1 ", model).strip()
        d["modelo"] = model
    # Ano: "ano 2025" ou ano solto plausível que não seja valor.
    m = re.search(r"\bano\s*(?:de\s*fabrica\w*\s*)?(19\d\d|20\d\d)\b", t)
    if not m:
        years = [y for y in re.findall(r"\b(19\d\d|20[0-2]\d)\b", t)
                 if 1990 <= int(y) <= datetime.now(BR_TZ).year + 1]
        if len(years) == 1:
            m = re.search(r"\b(" + years[0] + r")\b", t)
    if m:
        d["ano"] = m.group(1)
    # Valor: "paguei 95 mil", "valor de R$ 95.000", "custou 95 mil".
    m = re.search(
        r"(?:paguei|comprei por|custou|valor(?:\s+de|\s+pago)?|preco)"
        r"[^0-9]{0,12}(r\$\s*)?([0-9][0-9.,]*)\s*(mil)?", t)
    if m:
        val = _parse_valor(m.group(2) + (" mil" if m.group(3) else ""))
        if val and val >= 1000:
            d["valor"] = f"{val:,}".replace(",", ".")
    # Pernoite: CEP formatado ou nome da marina capitalizado.
    m = re.search(r"\b(\d{5})-(\d{3})\b", raw)
    if m:
        d["pernoite"] = f"CEP {m.group(1)}-{m.group(2)}"
    else:
        m = re.search(r"\b[Mm]arina\s+([A-ZÀ-Ú][\wÀ-ú]*"
                      r"(?:\s+[A-ZÀ-Ú][\wÀ-ú]*)*)", raw)
        if m:
            d["pernoite"] = "Marina " + m.group(1).strip()
    return d


def _extract_auto(text):
    """Dados auto já informados em texto livre (Etapa 1.5): CPF válido,
    placa, nascimento, CEP rotulado, estado civil e zero km explícito.
    Só padrões inequívocos; a ordem das perguntas faltantes não muda."""
    d = {}
    raw = text or ""
    t = norm(raw)
    for cand in re.findall(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", raw):
        digits = re.sub(r"[^\d]", "", cand)
        if _valid_cpf(digits):
            d["cpf"] = digits
            break
    m = re.search(r"\b([A-Za-z]{3})[- ]?(\d[A-Za-z]\d{2}|\d{4})\b", raw)
    if m and m.group(1).upper() not in ("CEP", "CPF"):
        d["placa"] = (m.group(1) + m.group(2)).upper()
    m = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", raw)
    if m:
        d["nascimento"] = m.group(1)
    m = re.search(r"\bcep\b[^0-9]{0,10}(\d{5})-?(\d{3})\b", t)
    if m:
        d["cep"] = m.group(1) + m.group(2)
    ec = _parse_estado_civil(None, raw)
    if ec and re.search(r"\b(casad|solteir|divorciad|separad|viuv)", t):
        d["estado_civil"] = ec
    if "zero km" in t or "0 km" in t:
        d["zero_km"] = "Sim"
    return d


def _parse_idades_saude(text, dedicated=False):
    """Idades de TODAS as pessoas do plano de saúde (Michel,
    2026-12-11). Aceita lista rotulada ("eu 43, esposa 40, filhos
    7 e 5"), lista explícita ("idades: 43, 40, 7, 5") e, na
    pergunta dedicada, idades separadas por vírgula. Valida
    0-120 e completude pelo nº de pessoas declarado (casal=2,
    "4 pessoas", só eu/individual=1; família sem todas as idades
    retorna None para o robô perguntar só isso). Sem suposição:
    número solto no checklist não vira idade de todo mundo."""
    t = norm(text or "")
    if not t:
        return None

    def valid(ages):
        return (bool(ages) and len(ages) <= 20
                and all(0 <= a <= 120 for a in ages))

    def expected():
        m = re.search(r"\b(\d{1,2})\s+pessoas?\b", t)
        if m:
            return int(m.group(1))
        if re.search(r"\bcasal\b", t):
            return 2
        if re.search(r"\b(so eu|somente eu|individual|so para mim|"
                     r"apenas eu|1 pessoa)\b", t):
            return 1
        return None

    def complete(ages):
        if not valid(ages):
            return None
        exp = expected()
        if exp is not None and len(ages) < exp:
            return None
        # Família/cônjuge/filhos mencionados mas só uma idade:
        # falta gente — pergunta dedicada em vez de assumir.
        if len(ages) == 1 and re.search(
                r"\b(familia|casal|esposa|marido|conjuge|filhos?|"
                r"filhas?|dependentes?)\b", t) and exp != 1:
            return None
        return ages

    # Lista explícita: "idades: 43, 40, 7, 5" / "idade de cada um: ..."
    m = re.search(r"\bidades?\b[^0-9]{0,20}((?:\d{1,3}[\s,;e]+)+\d{1,3}|\d{1,3})", t)
    if m and ("," in m.group(1) or " e " in m.group(1)
              or dedicated or expected() == 1):
        ages = [int(n) for n in re.findall(r"\d{1,3}", m.group(1))]
        # Não capturar o nº de pessoas como idade ("idades de 4 pessoas")
        if ages and re.search(r"\b" + str(ages[0]) + r"\s+pessoas?\b", t) \
                and len(ages) == 1:
            ages = []
        got = complete(ages)
        if got:
            return got
        if ages and not valid(ages):
            return None

    # Lista rotulada por pessoa, na ordem em que aparece.
    label = (r"(eu|responsavel|titular|esposa|marido|conjuge|"
             r"companheira|companheiro|filhos|filhas|filho|filha|"
             r"mae|pai|avo|irmao|irma|dependentes?)")
    ages = []
    for m in re.finditer(
            r"\b" + label + r"\b\s*(?:tem|com|de|:)?\s*"
            r"(\d{1,3}(?:\s*(?:,|e)\s*\d{1,3})*)", t):
        nums = [int(n) for n in re.findall(r"\d{1,3}", m.group(2))]
        # Só filhos/dependentes (plural) podem trazer várias idades
        # de uma vez; nos demais, a 1ª é a da pessoa rotulada.
        if m.group(1) not in ("filhos", "filhas", "dependentes"):
            nums = nums[:1]
        ages.extend(nums)
    if not ages:
        # "tenho 43 anos" / "minha idade é 43": idade do responsável.
        m = re.search(r"\b(?:tenho|minha idade(?:\s+e)?)\s*(\d{1,3})\b", t)
        if m:
            ages = [int(m.group(1))]
    if ages:
        return complete(ages)

    if dedicated:
        # Pergunta dedicada: todos os números são idades candidatas
        # ("43, 40, 7, 5", "só eu, 43"). Qualquer um fora de
        # 0-120 invalida a resposta inteira.
        nums = [int(n) for n in re.findall(r"\d+", t)]
        if nums and all(0 <= n <= 120 for n in nums):
            return complete(nums)
        return None

    # Checklist sem rótulo: só aceita idade única quando é
    # claramente individual ("só eu, Maria, 43, São Paulo, PF").
    if expected() == 1:
        nums = [int(n) for n in re.findall(r"\b\d{1,3}\b", t)
                if 0 <= int(n) <= 120]
        # Remove o "1" de "1 pessoa" se presente.
        if re.search(r"\b1\s+pessoa\b", t) and 1 in nums:
            nums.remove(1)
        if len(nums) == 1:
            return nums
    return None


def _urgency_or_sale_kind(t):
    """Classifica urgência real × hipotético × venda (Etapa 1.2).
    `t` normalizado. Retorna 'urgencia', 'hipotetico', 'venda',
    'venda_compra' ou None."""
    if not t:
        return None
    hypothetical = bool(re.search(
        r"\bse\b.*\b(bater|acontecer|roubar|furtar|vender|quebrar)\b", t)
        or re.search(r"\b(caso|hipoteticamente)\b", t)
        or ("cobre" in t and not re.search(
            r"\b(bati|bateram|roubaram|furtaram|afundou|naufragou)\b", t)))
    sold = bool(re.search(
        r"\bvendi\b.*\b(carro|jetski|jet ski|moto|lancha|veiculo|"
        r"embarcacao)\b", t))
    bought = bool(re.search(
        r"\b(comprei|troquei)\b.*\b(outro|outra|novo|nova|carro|"
        r"jetski|jet ski|moto|lancha)\b", t))
    if sold and hypothetical:
        return "hipotetico"
    if sold and bought:
        return "venda_compra"
    if sold:
        return "venda"
    real_event = bool(re.search(
        r"\b(bati|bateram|roubaram|furtaram|afundou|naufragou|"
        r"pegou fogo|capotou|colidi)\b", t)
        or re.search(r"\b(meu|minha)\b.*\b(foi roubad|foi furtad)", t)
        or re.search(r"\b(tive|sofr\w*|aconteceu)\b.*\bacidente\b", t)
        or re.search(r"\bpreciso\b.*\b(guincho|reboque|assistencia)\b", t)
        or re.search(r"\b(abrir|acionar|comunicar)\b.*\bsinistro\b", t))
    if real_event and not hypothetical:
        return "urgencia"
    if hypothetical and any(k in t for k in (
            "bater", "roubo", "roubar", "furtar", "acidente", "sinistro",
            "vender", "guincho")):
        return "hipotetico"
    return None


def _is_deferral(t):
    """Cliente não tem o dado agora (Etapa 1.3): a frase nunca pode
    ser gravada como nome/modelo/pernoite/etc. `t` normalizado."""
    if not t:
        return False
    patterns = (
        r"^nao sei\b", r"\bnao sei\b.*\b(cep|documento|modelo|placa|"
        r"valor|ano|nome|cpf|marina)\b",
        r"\bnao tenho\b.*\b(documento|comigo|agora|cep|placa)\b",
        r"\bnao estou com\b", r"\bvou confirmar\b",
        r"\bconfirmo depois\b", r"\bte mando\b.*\b(amanha|depois)\b",
        r"\bmando depois\b", r"\bdepois eu mando\b",
        r"\bnao lembro\b", r"\bpreciso confirmar\b",
        r"\bvou ver\b.*\b(te falo|depois)\b",
        r"\bagora nao consigo\b", r"\bnao tenho essa informacao\b",
    )
    return any(re.search(p, t) for p in patterns)

def _is_doubt_during_quote(text):
    """Pergunta/dúvida legítima no meio da coleta (não é dado nem
    urgência — urgência real é roteada antes). Exige forma de
    pergunta para não confundir resposta curta com dúvida."""
    t = norm(text or "")
    if not t:
        return False
    if re.search(r"\b(como|qual|quais|o que|por ?que|quando|onde|"
                 r"me explica|explica|duvida|antes de|posso|consigo|"
                 r"cobre|funciona)\b", t):
        return True
    return "?" in (text or "") and len(t.split()) >= 3


def _faq_nautico(t, contexto_nautico=False):
    """Dúvida náutica/Essor validada pelo Michel (2026-12-11) -> texto
    da resposta, "sinistro" (encaminhar ao Michel) ou None (fora do
    FAQ: encaminhar sem inventar). `t` já normalizado (sem acentos).

    Exige contexto náutico nos temas que também existem no auto
    (boleto, vistoria, assistência) para não responder errado a uma
    dúvida de carro.
    """
    nautico = contexto_nautico or any(k in t for k in (
        "jetski", "jet ski", "jet-ski", "nautico", "essor",
        "embarcacao", "sea-doo", "seadoo", "lancha"))
    # Sinistro já acontecido: sempre o Michel, nunca o 0800 da Essor.
    if nautico and any(k in t for k in (
            "sinistro", "bati", "acidente", "roubaram", "furtaram",
            "afundou", "naufragou", "quebrou o casco", "furou o casco")):
        return "sinistro"
    if "transporte terrestre" in t or (
            nautico and "carretinha" in t and "cobre" in t):
        return TEXTO_FAQ_NAUTICO_TRANSPORTE
    if "furto simples" in t or (nautico and "furto" in t) or (
            "amarrado" in t and ("pier" in t or "agua" in t)):
        return TEXTO_FAQ_NAUTICO_FURTO_SIMPLES
    if nautico and any(k in t for k in (
            "assistencia", "guincho", "reboque", "24 horas", "24h")):
        return TEXTO_FAQ_NAUTICO_ASSISTENCIA
    if nautico and any(k in t for k in (
            "competicao", "corrida", "locacao", "aluguel", "alugar",
            "trabalho")):
        return TEXTO_FAQ_NAUTICO_COMPETICAO
    if nautico and "boleto" in t and any(k in t for k in (
            "atras", "venc", "depois", "prazo")):
        return TEXTO_FAQ_NAUTICO_BOLETO
    if nautico and "vistoria" in t:
        answer = TEXTO_FAQ_NAUTICO_VISTORIA
        # Preço só quando o cliente pergunta (Michel, 2026-12-11).
        if any(k in t for k in ("quanto", "preco", "valor", "custa")):
            answer += TEXTO_FAQ_NAUTICO_VISTORIA_PRECO
        return answer
    if nautico and any(k in t for k in (
            "pernoite", "guardado", "guarda", "dorme", "marina",
            "em casa")) and any(k in t for k in (
            "cobre", "cobertura", "roub", "seguro")):
        return TEXTO_FAQ_NAUTICO_PERNOITE
    if nautico and any(k in t for k in (
            "cobre", "cobertura", "coberturas", "o que tem",
            "responsabilidade civil", "terceiros", "colisao",
            "franquia")):
        return TEXTO_FAQ_NAUTICO_APRESENTACAO
    return None
