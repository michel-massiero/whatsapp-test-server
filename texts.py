# -*- coding: utf-8 -*-
"""Exact approved texts (v3) from fluxo-whatsapp-atendimento-automatico.docx.

Every string below is copied verbatim from the approved flow document.
Do NOT edit these texts without Michel's approval — they are the
copy-paste texts the document defines. Variables {{...}} are filled
by the flow engine at send time.
"""

TEXTO_0 = (
    "Olá! 👋 Sou o assistente virtual do Michel, da Nobre Corretora de Seguros. "
    "Como posso ajudar?"
)

TEXTO_0_1 = (
    "Antes de começar: os dados que você informar aqui serão usados apenas para "
    "preparar sua cotação ou responder à sua dúvida, conforme a Lei Geral de "
    "Proteção de Dados (LGPD). Não compartilhamos seus dados com terceiros fora "
    "das seguradoras envolvidas na cotação.\n\nTudo bem continuar?"
)

TEXTO_0_2 = (
    "Entendi. Só para confirmar: você quer fazer uma cotação, tirar uma dúvida "
    "ou já é cliente?"
)

TEXTO_1 = "Como posso ajudar?"

TEXTO_2 = (
    "Ótimo! Para eu pedir só os dados certos, me conta: qual seguro você quer cotar?"
)

# --- Náutico / Jetski (Essor) ---
TEXTO_3N = (
    "Perfeito, seguro náutico / jetski. 🚤\n\n"
    "São 6 perguntas rápidas, uma de cada vez. No final você confere tudo "
    "antes de eu enviar para cotação.\n\nVamos começar?"
)
TEXTO_3N_1 = (
    "1 de 6 — Qual é o nome completo do proprietário da embarcação?\n\n"
    "Escreva exatamente como está no documento."
)
TEXTO_3N_2 = (
    "2 de 6 — Qual é o fabricante?\n\n"
    "Na maioria dos casos é Sea-Doo, mas confirma pra mim:"
)
TEXTO_3N_2_OUTRO = "Qual fabricante? Escreva o nome."
TEXTO_3N_3 = (
    "3 de 6 — Qual é o modelo do jetski?\n\n"
    "Ex.: GTI 130, GTX 170, RXP-X 300."
)
TEXTO_3N_4 = (
    "4 de 6 — Qual é o ano de fabricação?\n\n"
    "Escreva só o ano. Ex.: 2023."
)
TEXTO_3N_5 = (
    "5 de 6 — Qual foi o valor pago pelo jetski? (em R$)\n\n"
    "Esse valor é a base da cotação, então vale conferir na nota / recibo."
)
TEXTO_INDICACAO = (
    "Só para cadastro: quem te indicou a Nobre Corretora?\n\n"
    "Se preferir, pode pular."
)
TEXTO_3N_6 = (
    "6 de 6 — Onde o jetski fica guardado / pernoita?\n\n"
    "Me passa o CEP do local ou o nome da marina."
)
TEXTO_9N_TEMPLATE = (
    "Pronto, {primeiro_nome}! Confere se está tudo certo:\n\n"
    "📋 RESUMO DA SUA COTAÇÃO — NÁUTICO / JETSKI\n"
    "• Proprietário: {nome}\n"
    "• Fabricante: {fabricante}\n"
    "• Modelo: {modelo}\n"
    "• Ano: {ano}\n"
    "• Valor: R$ {valor}\n"
    "• Pernoite: {pernoite}\n\n"
    "Está tudo correto?"
)

# --- Auto ---
# Perfil mínimo (treinamento 2026-12-11: Tokio/Allianz/Mapfre/Suhai e
# grupo Porto): nome, CPF, nascimento, estado civil, CEP de pernoite,
# placa primeiro (o portal puxa o carro automático), zero km + UF da
# nota fiscal, uso, garagem fechada, condutores residentes 18-25 e
# seguro atual. Nada de perfil longo (profissão, km/mês, distância...).
TEXTO_3A = (
    "Perfeito, seguro auto. 🚗\n\n"
    "Vou te pedir os dados do condutor principal e do carro, um de cada vez. "
    "No final você confere tudo antes de eu enviar para cotação."
)
TEXTO_3A_1 = (
    "Qual é o seu nome completo?\n\n"
    "Na sequência vou precisar do seu CPF — ele é obrigatório para as "
    "seguradoras calcularem o preço. Ele é usado só para esta cotação."
)
TEXTO_3A_2 = (
    "Qual é o seu CPF?\n\n"
    "Escreva só os números. Ex.: 00000000000."
)
TEXTO_3A_3 = (
    "Qual é a sua data de nascimento?\n\n"
    "Ex.: 15/08/1985."
)
TEXTO_3A_ESTADO_CIVIL = "Qual é o seu estado civil?"
TEXTO_3A_4 = (
    "Qual é o CEP onde o carro pernoita (fica à noite)?\n\n"
    "Escreva só os números. Ex.: 00000000."
)
TEXTO_3A_5 = (
    "Qual é a placa do carro?\n\n"
    "Com a placa eu já puxo os dados do carro automaticamente nas "
    "seguradoras. Se ainda não tiver placa (carro zero km ou em compra), "
    "escreva SEM PLACA que eu te peço marca, modelo e ano."
)
TEXTO_3A_ZERO_KM = "O carro é zero km?"
TEXTO_3A_UF_NF = (
    "Qual é o estado (UF) da nota fiscal do carro?\n\n"
    "Ex.: SP, RJ, MG."
)
TEXTO_3A_6 = "Como você usa o carro na maior parte do tempo?"
TEXTO_3A_7 = (
    "O carro fica em garagem fechada à noite? E você já tem seguro auto hoje?"
)
TEXTO_3A_COND_18_25 = (
    "Mora com você alguém de 18 a 25 anos que possa dirigir o carro?"
)

# --- Outros ramos ---
TEXTO_3R = (
    "Perfeito, seguro residencial. 🏠\n\n"
    "Me passa, por favor:\n"
    "1) CEP do imóvel\n"
    "2) É casa ou apartamento?\n"
    "3) O imóvel é próprio ou alugado?\n"
    "4) Valor aproximado do imóvel (em R$)\n\n"
    "Pode responder tudo numa mensagem só, nessa ordem."
)
TEXTO_3S = (
    "Perfeito, plano / seguro de saúde. \n\n"
    "Me conta:\n"
    "1) Seu nome completo\n"
    "2) Sua idade\n"
    "3) Cidade onde você mora\n"
    "4) Quantas pessoas entrariam no plano (só você, casal, família)? "
    "Me passa a idade de cada uma "
    "(ex.: eu 43, esposa 40, filhos 7 e 5)\n"
    "5) É para pessoa física ou pela empresa / CNPJ?\n\n"
    "Pode responder tudo numa mensagem só, nessa ordem."
)
TEXTO_3S_IDADES = (
    "Para fechar a cotação de saúde, preciso da idade de todas as "
    "pessoas que vão entrar no plano. Pode me passar?\n\n"
    "Ex.: eu 43, esposa 40, filhos 7 e 5 — ou só as idades "
    "separadas por vírgula: 43, 40, 7, 5."
)
TEXTO_3V = (
    "Perfeito, seguro de vida.\n\n"
    "Me conta:\n"
    "1) Seu nome completo\n"
    "2) Sua data de nascimento\n"
    "3) Sua profissão\n"
    "4) Que valor de cobertura você tem em mente? (Se não souber, escreva "
    "NÃO SEI — a gente te ajuda a calcular)"
)
TEXTO_3E = (
    "Perfeito, seguro empresarial.\n\n"
    "Me conta:\n"
    "1) Nome da empresa e ramo de atividade\n"
    "2) Cidade da empresa\n"
    "3) O que você quer proteger? Pode escrever mais de uma opção: "
    "prédio/estoque, máquinas, funcionários, responsabilidade civil ou outro.\n"
    "4) Já tem seguro empresarial hoje?"
)
TEXTO_3O = (
    "Sem problema! Me conta em uma frase que tipo de seguro você procura e para o quê.\n\n"
    "Ex.: “seguro para minha moto”, “seguro viagem para a família”, “consórcio”.\n\n"
    "Com isso eu já direciono para a pessoa certa da equipe."
)

# --- Dúvidas ---
TEXTO_4 = "Claro, vou te ajudar! Sobre o que é a sua dúvida?"
TEXTO_4_1 = (
    "Funciona assim:\n\n"
    "1) Você me passa os dados aqui pelo WhatsApp, a qualquer hora — a coleta "
    "funciona 24 horas.\n"
    "2) Em horário comercial, das 08h30 às 18h (horário de Brasília), seu "
    "orçamento sobe no sistema e nossa equipe cota nas seguradoras parceiras. "
    "Fora desse horário, seus dados ficam guardados e sobem assim que o "
    "horário comercial começar.\n"
    "3) Você recebe as opções com preço e coberturas para comparar, sem compromisso.\n"
    "4) Escolhendo uma, a gente emite a proposta e te acompanha até a apólice "
    "ficar ativa.\n\n"
    "Pedir a cotação não gera cobrança nem obrigação de fechar."
)
TEXTO_4_2 = (
    "Depende do seguro, mas em geral pedimos:\n\n"
    "• Documento de identidade e CPF\n"
    "• Comprovante de endereço / CEP de pernoite\n"
    "• Documento do bem (carro, embarcação ou imóvel)\n\n"
    "Para jetski/embarcação, depois da cotação aprovada podem ser pedidos "
    "também o título da embarcação e o laudo de vistoria.\n\n"
    "Se quiser, já começo sua cotação agora e vou te dizendo o que falta em "
    "cada etapa."
)
TEXTO_4_3 = (
    "As formas de pagamento e o número de parcelas variam conforme a seguradora "
    "e o seguro escolhido — por isso o valor exato só aparece na cotação.\n\n"
    "O que posso te garantir aqui: antes de fechar, você vê o valor total, o "
    "valor de cada parcela e a forma de pagamento, e só confirma se estiver "
    "de acordo.\n\n"
    "Quer que eu inicie uma cotação para você ver os valores do seu caso?"
)
TEXTO_4_6 = (
    "Pode escrever sua dúvida com suas palavras, do jeito que preferir.\n\n"
    "Se eu tiver a resposta, te respondo na hora. Se for algo específico do "
    "seu caso, passo para o Michel já com a sua pergunta registrada."
)
TEXTO_4_7 = (
    "Essa é uma dúvida específica e eu não quero te passar uma informação errada.\n\n"
    "Já registrei sua pergunta e passei para o Michel, que continua daqui "
    "mesmo, nesta conversa. Você não precisa repetir nada."
)
TEXTO_4_8 = "Isso respondeu à sua dúvida?"

# --- Dúvidas náutico / Essor (validadas pelo Michel, 2026-12-11) ---
# No jeito de falar do Michel na apresentação da cotação. Sinistro
# sempre encaminha para o Michel; o telefone 0800 da Essor NÃO funciona
# e nunca deve ser passado ao cliente.
TEXTO_FAQ_NAUTICO_APRESENTACAO = (
    "Hoje em dia só existe uma seguradora no mercado que faz seguro de "
    "jetski, tá bom? Que é a Essor.\n\n"
    "A cobertura básica já cobre roubo, furto qualificado, incêndio e "
    "naufrágio: é a cobertura total do seu jetski dentro de águas "
    "nacionais. Seja mar, rio, represa, onde você estiver navegando tem "
    "cobertura.\n\n"
    "Fora isso tem a cobertura de colisão, que é praticamente igual à de "
    "carro: você bate, furou o casco, ficou R$ 40 mil pra arrumar, você "
    "paga a franquia e a companhia paga o restante.\n\n"
    "E na cotação que a gente monta entram também duas coberturas "
    "adicionais: a responsabilidade civil, que é a cobertura de "
    "terceiros, caso você cause algum dano a outra embarcação ou num "
    "píer; e o transporte terrestre, que cobre o jetski fora da água em "
    "qualquer lugar.\n\n"
    "Esse é o seguro mais completo de jetski. 🚤"
)
TEXTO_FAQ_NAUTICO_TRANSPORTE = (
    "A cobertura de transporte terrestre cobre o seu jetski quando ele "
    "estiver fora da água em qualquer lugar, tá bom?\n\n"
    "Por exemplo: você foi viajar de carro e roubaram o carro junto com "
    "o jet, tem cobertura. Estava descendo a serra e o jetski soltou da "
    "carretinha, tem cobertura. Foi viajar pra Avaré, entraram na casa "
    "do seu amigo e roubaram o jetski, também tem cobertura.\n\n"
    "Sem essa cobertura, fora da água o seguro só cobre no endereço de "
    "pernoite que foi informado na cotação. Ela já entra na cotação que "
    "a gente monta pra você."
)
TEXTO_FAQ_NAUTICO_FURTO_SIMPLES = (
    "Boa pergunta, porque aqui tem um detalhe importante: o seguro cobre "
    "roubo e furto qualificado, que é o furto que deixa vestígios, como "
    "um arrombamento. Furto simples não cobre.\n\n"
    "Um exemplo: você alugou uma casa com pé na represa, ficou com "
    "preguiça de subir o jet à noite e deixou ele na água, só amarrado "
    "no píer. No outro dia voltou e ele não estava lá. Isso é furto "
    "simples, sem vestígio nenhum, e não tem cobertura.\n\n"
    "Então a dica é: à noite, sobe o jet da água ou guarda num local "
    "fechado, tá bom?"
)
TEXTO_FAQ_NAUTICO_ASSISTENCIA = (
    "Essa é a única cobertura que o seguro de jetski não tem: assistência "
    "24 horas não existe pra jetski, tá bom? Não tem guincho nem reboque "
    "como no seguro de carro.\n\n"
    "Se acontecer alguma coisa, você fala direto com a gente aqui mesmo, "
    "neste WhatsApp, que o Michel te orienta no que fazer."
)
TEXTO_FAQ_NAUTICO_PERNOITE = (
    "O endereço de pernoite que você informa na cotação já fica coberto "
    "na cobertura básica, mesmo sem a cobertura de transporte "
    "terrestre.\n\n"
    "Ou seja: informou que o jet dorme na sua casa e roubaram na sua "
    "casa, tem cobertura. Informou que dorme numa marina e entraram lá "
    "e roubaram, também tem cobertura.\n\n"
    "O transporte terrestre é o que amplia isso pra qualquer lugar fora "
    "da água, fora do endereço de pernoite."
)
TEXTO_FAQ_NAUTICO_COMPETICAO = (
    "Não cobre, tá bom? Competição de jetski nunca tem cobertura, e jet "
    "de locação ou de trabalho também não.\n\n"
    "O seguro de jetski é só pra uso de esporte e recreio."
)
TEXTO_FAQ_NAUTICO_BOLETO = (
    "O mesmo boleto pode ser pago até 10 dias depois do vencimento, sem "
    "precisar emitir outro.\n\n"
    "Passou dos 10 dias, aí tem que solicitar um boleto novo — atualmente "
    "a Essor está aceitando o pagamento até 15 dias de atraso.\n\n"
    "Se o seu já passou disso, me avisa aqui que a gente vê o seu caso "
    "com o Michel."
)
TEXTO_FAQ_NAUTICO_VISTORIA = (
    "A vistoria é obrigatória pra fechar o seguro, com uma exceção: "
    "jetski zero km com a nota fiscal no valor correto do jet dispensa a "
    "vistoria. Se a nota sair com valor diferente, a famosa nota baixa, "
    "aí precisa de vistoria.\n\n"
    "Ela é feita por uma empresa homologada da Essor, a gente trabalha "
    "com a Tech Survey: a gente agenda, eles ligam pra você pra marcar o "
    "dia e o local, e o laudo sai em até 1 dia útil depois da vistoria.\n\n"
    "E o laudo vale por 2 anos, então serve pro primeiro ano e pra "
    "renovação, sem pagar vistoria de novo."
)
TEXTO_FAQ_NAUTICO_VISTORIA_PRECO = (
    "\n\nSobre o valor: em São Paulo a vistoria custa R$ 275. Em outras "
    "cidades a gente confirma o valor antes de agendar, tá bom?"
)
TEXTO_FAQ_NAUTICO_SINISTRO = (
    "Sinto muito pelo ocorrido. Sinistro a gente trata direto com o "
    "Michel, pra não perder nenhum prazo e não te passar nenhuma "
    "informação errada.\n\n"
    "Já passei sua conversa pra ele aqui mesmo, neste WhatsApp. Se "
    "puder, já deixa escrito o que aconteceu, quando e onde, que ele "
    "continua daqui com você."
)

# --- Já sou cliente / encaminhamento / encerramento ---
TEXTO_5 = "Certo. O que você precisa?"
TEXTO_5_1 = (
    "Sinto muito pelo ocorrido. Assistência e sinistro a gente trata direto "
    "com o Michel, para não perder nenhum prazo.\n\n"
    "Já passei sua conversa para ele. Se puder, me conta aqui: o que aconteceu, "
    "quando e onde? Se tiver, já deixa separado o número da apólice e fotos.\n\n"
    "Em caso de risco para pessoas, ligue primeiro para os serviços de "
    "emergência da sua cidade."
)
TEXTO_5_2 = (
    "Sem problema. Me passa seu nome completo e qual é o seguro.\n\n"
    "Se souber, manda também o número da apólice. Com isso eu já localizo e "
    "peço o boleto ou a segunda via para você."
)
TEXTO_5_3 = (
    "Para renovar, o ideal é começar com pelo menos 15 dias de antecedência "
    "do vencimento. Assim dá tempo de cotar de novo e comparar, em vez de "
    "renovar no automático.\n\n"
    "Me passa seu nome completo e qual seguro você quer renovar, que eu já "
    "direciono para o Michel."
)
TEXTO_5_4 = (
    "Pronto. Já passei sua conversa direto para o Michel.\n\n"
    "Pode escrever aqui o que você precisa. Ele responde pessoalmente assim "
    "que vir sua mensagem."
)
TEXTO_5_5 = (
    "Sem problema. Me conta com suas palavras o que você precisa.\n\n"
    "Pode ser uma alteração na apólice, uma dúvida sobre o seu seguro ou "
    "qualquer outro assunto."
)
TEXTO_5_6_TEMPLATE = (
    "Obrigado, {primeiro_nome}. Já registrei o seu pedido e passei para "
    "atendimento, com tudo o que você me contou aqui. Você não vai precisar repetir."
)
TEXTO_5_7 = "Claro, pode escrever por aqui."

TEXTO_9_TEMPLATE = (
    "Pronto, {primeiro_nome}! Confere se está tudo certo:\n\n"
    "📋 RESUMO DA SUA COTAÇÃO — {ramo}\n"
    "{linhas}\n\n"
    "Está tudo correto?"
)

TEXTO_10 = (
    "Recebido e enviado para cotação! ✅\n\n"
    "Nossa equipe vai preparar suas opções e te chamar aqui mesmo, neste "
    "WhatsApp, com os valores e as coberturas para você comparar.\n\n"
    "Se precisar de mais alguma coisa enquanto isso, é só mandar mensagem aqui.\n\n"
    "Obrigado pela confiança na Nobre!"
)
TEXTO_10F = (
    "Recebido! ✅ Seus dados estão guardados.\n\n"
    "Um aviso: o orçamento só sobe no sistema em horário comercial, das 08h30 "
    "às 18h (horário de Brasília). Sua cotação sobe assim que ele começar. "
    "Você não precisa enviar nada de novo.\n\n"
    "Quando o orçamento estiver pronto, te chamamos aqui mesmo, neste "
    "WhatsApp, com os valores e as coberturas para você comparar.\n\n"
    "Obrigado pela confiança na Nobre!"
)
TEXTO_10_1 = (
    "Perfeito! Fico à disposição por aqui.\n\n"
    "Se precisar de uma cotação ou surgir outra dúvida, é só mandar mensagem. "
    "O menu aparece de novo automaticamente.\n\n"
    "Obrigado pela confiança na Nobre!"
)
# Resposta pronta para pergunta sobre horário de funcionamento.
# A cotação só sobe no sistema em horário comercial, mas os dados podem
# ser enviados a qualquer hora; se alguém da equipe vir a mensagem fora
# do horário, entra em contato.
TEXTO_HORARIO = (
    "O atendimento para cotações funciona em horário comercial, das 08h30 "
    "às 18h00 (horário de Brasília). Você pode enviar os dados a qualquer "
    "hora por aqui — e se alguém da nossa equipe vir a sua mensagem fora "
    "do horário, entra em contato com você. 👍"
)
# Confirmação explícita do cancelamento (doc: "confirmar o cancelamento
# e encerrar"). O fecho genérico (Texto 10.1) não dizia que a cotação
# tinha sido cancelada.
TEXTO_CANCELAR = (
    "Tudo bem, cancelei a sua cotação. 👍\n\n"
    "Se quiser retomar depois, é só escrever aqui."
)
# Agradecimento quando o cliente só confirma/agradece depois de finalizar
# (ex.: "Ok, fico no aguardo") — sem reabrir o menu (Michel, 2026-12-11).
TEXTO_AGRADECIMENTO = (
    "Por nada! 👍 Se precisar de qualquer outra coisa, é só escrever aqui."
)
TEXTO_11 = (
    "Só um aviso: você pode enviar os dados e tirar dúvidas por aqui a qualquer "
    "hora. Mas o orçamento só sobe no sistema em horário comercial, das 08h30 "
    "às 18h (horário de Brasília).\n\n"
    "Se você enviar fora desse horário, os dados ficam guardados e a cotação "
    "sobe assim que o horário comercial começar, sem você precisar repetir nada."
)
TEXTO_12_TEMPLATE = (
    "Oi, {primeiro_nome}, ainda está por aí? 👀\n\n"
    "Paramos no meio da sua solicitação. Se quiser, continuamos exatamente de "
    "onde paramos — é só responder aqui.\n\n"
    "Se preferir, digite MENU para recomeçar ou escreva “quero falar com o "
    "Michel” para falar direto com ele."
)
TEXTO_13 = (
    "Não entendi essa resposta — desculpa! 🙏\n\n"
    "Vamos de novo, usando os botões abaixo ou escrevendo exatamente como no "
    "exemplo que te mostrei."
)
TEXTO_13_1 = (
    "Está difícil por aqui. Melhor eu te passar direto para o Michel, para a "
    "gente não perder tempo.\n\n"
    "Já passei seu atendimento com tudo o que você informou até agora."
)
TEXTO_14_TEMPLATE = (
    "Falta um dado obrigatório para a sua cotação: {dado_em_falta}.\n\n"
    "Eu preciso dele para conseguir cotar — sem esse dado, a cotação não é possível.\n\n"
    "Pode me passar agora? {exemplo_do_dado}"
)

# --- Templates Meta (seção 14) — categoria Utilidade, pt-BR ---
# Builders only: these are sent via the template API when a return happens
# more than 24h after the client's last message. Never sent automatically
# by the test server without an explicit operator action.
TEMPLATES = {
    "cotacao_pronta": {
        "category": "UTILITY",
        "language": "pt_BR",
        "body": (
            "Olá, {{1}}! Sua cotação de {{2}} ficou pronta. ✅\n\n"
            "Segue o PDF com os valores e as coberturas para você comparar. "
            "Se quiser, já te explico as opções por aqui."
        ),
        "header_document": True,
    },
    "cotacao_em_andamento": {
        "category": "UTILITY",
        "language": "pt_BR",
        "body": (
            "Olá, {{1}}! Passando para avisar: os dados da sua cotação de {{2}}, "
            "enviados fora do horário comercial, já subiram no sistema e ela "
            "está em andamento.\n\n"
            "Assim que ficar pronta, te chamo aqui com o PDF."
        ),
        "header_document": False,
    },
    "boleto_disponivel": {
        "category": "UTILITY",
        "language": "pt_BR",
        "body": (
            "Olá, {{1}}! O boleto do seu seguro {{2}} já está disponível.\n\n"
            "Segue em anexo. Qualquer dúvida sobre o pagamento, é só responder "
            "por aqui."
        ),
        "header_document": True,
    },
    "retomar_atendimento": {
        "category": "UTILITY",
        "language": "pt_BR",
        "body": (
            "Olá, {{1}}! Aqui é o Michel, da Nobre Corretora de Seguros.\n\n"
            "Estou dando retorno sobre o seu pedido de {{2}}. Pode me responder "
            "por aqui."
        ),
        "header_document": False,
    },
    "renovacao_proxima": {
        "category": "UTILITY",
        "language": "pt_BR",
        "body": (
            "Olá, {{1}}! Sua apólice do seguro {{2}} vence em {{3}}.\n\n"
            "Se quiser renovar, é só responder esta mensagem."
        ),
        "header_document": False,
    },
}

# --- Interactive menus (ids must be <= 256 chars; list row titles <= 24 chars) ---
MAIN_LIST = [
    ("main_cotacao", "Fazer cotação"),
    ("main_duvida", "Tirar uma dúvida"),
    ("main_ja_sou", "Já sou cliente"),
    ("main_particular", "Particular"),
]
RAMO_LIST = [
    ("ramo_nautico", "Náutico / Jetski"),
    ("ramo_auto", "Auto"),
    ("ramo_residencial", "Residencial"),
    ("ramo_saude", "Saúde"),
    ("ramo_vida", "Vida"),
    ("ramo_empresarial", "Empresarial"),
    ("ramo_outro", "Outro ramo"),
]
JA_SOU_LIST = [
    ("ja_assistencia", "Assistência ou sinistro"),
    ("ja_boleto", "Boleto ou segunda via"),
    ("ja_renovacao", "Renovação"),
    ("ja_michel", "Falar com o Michel"),
    ("ja_outro", "Outro assunto"),
]
# "Documentos necessários" removido (Michel, 2026-12-11): cada ramo
# pede uma coisa; resposta genérica não faz sentido no menu.
DUVIDA_LIST = [
    ("duvida_como_funciona", "Como funciona a cotação"),
    ("duvida_nautico", "Jetski: o que cobre"),
    ("duvida_pagamento", "Pagamento e parcelamento"),
    ("duvida_outra", "Outra dúvida"),
]
ESTADO_CIVIL_LIST = [
    ("ec_casado", "Casado / União estável"),
    ("ec_solteiro", "Solteiro(a)"),
    ("ec_divorciado", "Divorciado / Separado"),
    ("ec_viuvo", "Viúvo(a)"),
]
