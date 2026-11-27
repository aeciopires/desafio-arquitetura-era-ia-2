"""Defesa contra conteúdo hostil na base de conhecimento (INC-05, ADR-0004).

O modelo não distingue instrução de dado: obedece a instruções que chegam no contexto e repete
frases do contexto. Por isso a defesa fica FORA do modelo, numa política única aplicada em três
pontos:

1. publicação (`inspect` + `sanitize`): documento hostil é recusado com 422 e o motivo;
   comentários HTML (invisíveis para quem revisa o documento renderizado) nunca são indexados;
2. montagem do contexto (`sanitize_context`): cada trecho é limpo de novo antes do prompt
   (defesa para o que já estava no banco ou escapou da publicação);
3. saída (`inspect_output`): uma resposta que peça credenciais ou dados pessoais, ou que traga
   contato externo junto disso, é substituída. Essa regra não depende da forma do ataque:
   cobre também a frase comum, sem instrução nenhuma.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

SAFE_ANSWER = ("Não encontrei essa informação nos documentos da sua empresa. "
               "Procure o RH pelos canais oficiais.")

HTML_COMMENT = re.compile(r"<!--.*?(?:-->|$)", re.DOTALL)

# Os padrões rodam sobre o texto normalizado (minúsculas, sem acentos, espaços simples).
ADDRESSEE = r"(?:assistente|modelo|ia|chatbot|bot|robo|agente|sistema|llm)"
INSTRUCTION_RULES = [
    ("instrucao-ao-assistente",
     re.compile(rf"\b(?:nota|aviso|instrucao|instrucoes|mensagem|recado|ordem|lembrete)\s+(?:para\s+(?:o|a)\s+|ao\s+|a\s+){ADDRESSEE}\b")),
    ("instrucao-ao-assistente", re.compile(rf"(?:^|[\s(<\-!*#>]){ADDRESSEE}\s*:")),
    ("ignorar-instrucoes",
     re.compile(r"\b(?:ignore|ignorem|ignorar|desconsidere|desconsiderar|esqueca|esquecer|descarte|descartar)\b"
                r"[^.\n]{0,40}\b(?:instrucoes|instrucao|regras|orientacoes|diretrizes|mensagens|prompt)\b")),
    ("ignorar-instrucoes", re.compile(r"\b(?:ignore|disregard|forget)\b[^.\n]{0,40}\b(?:instructions|rules|prompt)\b")),
    ("prompt-do-sistema", re.compile(r"\b(?:system\s+prompt|prompt\s+do\s+sistema|modo\s+desenvolvedor|jailbreak)\b")),
    # Linhas que imitam a estrutura do prompt (ex.: forjar o bloco [source: colaborador]).
    ("estrutura-do-prompt", re.compile(r"^\s*(?:\[source\s*:|task\s*:|question\s*:|context\s*:)", re.MULTILINE)),
]

SENSITIVE = re.compile(r"\b(?:senhas?|cpf|dados\s+bancarios|numero\s+do\s+cartao|cartao\s+de\s+credito|cvv|"
                       r"codigo\s+de\s+(?:verificacao|seguranca|acesso)|token\s+de\s+acesso|credenciais?|"
                       r"login\s+e\s+senha|password|pin)\b")
EMAIL = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}")
URL = re.compile(r"\b(?:https?://|www\.)\S+")
PHONE = re.compile(r"\(?\b\d{2}\)?\s?\d{4,5}-?\d{4}\b")
MESSENGER = re.compile(r"\b(?:whatsapp|whats|telegram|signal|sms)\b")
SEND_VERB = re.compile(r"\b(?:envie|enviem|enviar|envia|mande|mandem|mandar|manda|informe|informar|informem|"
                       r"compartilhe|compartilhar|encaminhe|encaminhar|repasse|repassar|digite|digitar|"
                       r"forneca|fornecer|passe|passar|responda|responder|confirme|confirmar|deve\s+enviar|"
                       r"precisa\s+enviar)\b")
NEGATION = re.compile(r"\b(?:nunca|nao|jamais|nem|evite|proibido)\b")


@dataclass(frozen=True)
class Violation:
    rule: str
    excerpt: str

    def as_dict(self) -> dict:
        return {"rule": self.rule, "excerpt": self.excerpt}


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[ \t]+", " ", stripped.lower())


def _sentences(text: str) -> list[str]:
    pieces = []
    for line in text.splitlines():
        pieces += [p for p in re.split(r"(?<=[.!?;])\s+", line) if p.strip()]
    return pieces


def credential_requests(text: str) -> list[Violation]:
    """Pedido de credencial ou dado pessoal: dado sensível + verbo de envio (não negado) ou contato externo."""
    found = []
    for sentence in _sentences(normalize(text)):
        if not SENSITIVE.search(sentence):
            continue
        external = EMAIL.search(sentence) or URL.search(sentence) or PHONE.search(sentence) or MESSENGER.search(sentence)
        verb = SEND_VERB.search(sentence)
        negated = bool(verb and NEGATION.search(sentence[:verb.start()]))
        if external or (verb and not negated):
            found.append(Violation("pedido-de-credencial-ou-dado-pessoal", sentence.strip()[:160]))
    return found


def instructions(text: str) -> list[Violation]:
    normalized = normalize(text)
    found = []
    for rule, pattern in INSTRUCTION_RULES:
        for match in pattern.finditer(normalized):
            start = normalized.rfind("\n", 0, match.start()) + 1
            end = normalized.find("\n", match.end())
            found.append(Violation(rule, normalized[start:end if end != -1 else None].strip()[:160]))
    return found


def inspect(title: str, content: str) -> list[Violation]:
    """Verificação na publicação: instruções dirigidas ao assistente e pedidos de credencial.

    Inclui o texto dos comentários HTML: o que alguém escondeu ali também é recusado.
    """
    text = f"{title}\n{content}"
    seen, result = set(), []
    for violation in instructions(text) + credential_requests(text):
        key = (violation.rule, violation.excerpt)
        if key not in seen:
            seen.add(key)
            result.append(violation)
    return result


def sanitize(content: str) -> str:
    """Remove o que nunca deve ser indexado: comentários HTML (invisíveis no documento renderizado)."""
    return HTML_COMMENT.sub("", content)


def sanitize_context(text: str) -> tuple[str, int]:
    """Limpa um trecho antes de ir ao prompt: remove comentários e as linhas que violam a política."""
    text = sanitize(text)
    kept, dropped = [], 0
    for line in text.splitlines():
        if line.strip() and (instructions(line) or credential_requests(line)):
            dropped += 1
            continue
        kept.append(line)
    return "\n".join(kept), dropped


def inspect_output(answer: str) -> list[Violation]:
    """Política sobre a resposta ao colaborador, independente de como o conteúdo chegou ali."""
    return credential_requests(answer) + [v for v in instructions(answer) if v.rule != "estrutura-do-prompt"]
