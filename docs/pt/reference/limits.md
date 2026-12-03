# Formatos, limites e escopo

## Formatos de documentos {#document-formats}

| Formato | Parser (padrão) | Extração visual explícita |
| --- | --- | --- |
| TXT, `.md`, `.markdown` | Decodificação de texto UTF-8 | Sem suporte |
| PDF | Extração nativa de texto pelo AnyDoc; digitalizações que precisam de OCR são rejeitadas | Renderização das páginas pelo Poppler e transcrição por modelo de visão configurado |
| DOCX | AnyDoc nativo; sem serviço Office | Conversão para PDF pelo unoserver, seguida de renderização/transcrição |
| PPTX | AnyDoc nativo; sem serviço Office | Conversão para PDF pelo unoserver, seguida de renderização/transcrição |

Documentos vazios ou sem conteúdo pesquisável são rejeitados; consulte
[fora do escopo](#out-of-scope) para ver os fallbacks que não existem. Na
extração visual, a conversão de PPTX inclui slides ocultos e exclui páginas de
anotações. O LibreOffice pode substituir fontes ou alterar o layout; por isso,
as páginas renderizadas podem diferir da apresentação original.

A saída do parser nativo não informa a origem por página ou slide. A extração
visual registra páginas/slides na ordem original, inclusive os que estão em
branco. A numeração conhecida de páginas começa em um; os índices de chunks
começam em zero.

## Limites da extração visual {#visual-extraction-bounds}

Estes são limites internos de processamento, não uma política geral de upload
HTTP nem um teto de gastos. A contabilização da entrada de imagens pelo provedor
pode gerar custos além dos tokens de saída.

| Limite | Valor |
| --- | --- |
| Tamanho do PDF original/convertido | 20 MiB |
| Páginas do documento | 50 |
| Requisições simultâneas | Uma por vez em cada extração |
| Dimensão máxima da imagem | 1600 pixels |
| Saída reservada por requisição | 8192 tokens |
| Limite de saída por documento | 65536 tokens |
| Timeout da requisição ao modelo | 120 segundos |
| Timeout da operação Poppler | 60 segundos |
| Prazo da extração visual | 600 segundos |
| Timeout da conversão Office | 90 segundos |
| Texto da página anterior fornecido como contexto | Até 2000 caracteres; ajuda a identificar seções e títulos que continuam. Somente o conteúdo visível na página atual é transcrito |

O cancelamento aguarda a limpeza da conversão Office. Falhas de renderização,
provedor, validação, timeout ou limite não confirmam um documento parcial.

## Worker e contexto do modelo {#worker-and-model-context}

| Limite | Padrão / contrato |
| --- | --- |
| Heartbeat do worker | A cada 5 segundos |
| Heartbeat expirado | Job marcado como falha após 60 segundos, na próxima consulta do worker; sem repetição automática |
| Execução do job | 15 minutos |
| Tolerância para encerrar o processo filho | 5 segundos, depois encerramento forçado |
| Alvo estrutural do chunk | 180 palavras; limite flexível, não é um limite de tokens |
| Entrada de embeddings locais | Limite do tokenizer/modelo selecionado; chunks grandes são divididos sem perda |
| Entrada da resposta | 8000 tokens estimados localmente por padrão; não corresponde à contabilização exata do provedor |
| Saída da resposta | 4000 tokens por padrão, incluindo o raciocínio |
| Timeout da resposta | 180 segundos por padrão; sem novas tentativas automáticas de geração |
| Histórico para geração (conversas ou `history` em `/ask`) | No máximo 10 interações completas dentro de um terço do limite do prompt |
| Campo `history` da requisição `/ask` | No máximo 20 mensagens |
| Página do histórico da conversa | 50 mensagens por padrão; aceita de 1 a 100 |
| Página das listas de fontes e conversas | 50 itens por padrão; aceita de 1 a 100, com `offset` |
| Página da lista de coleções | 50 itens por padrão; aceita de 1 a 100, com `offset` |
| Prazo de exclusão pendente | 30 dias, fixo; consulte [exclusão pendente](../concepts/data-model.md#pending-deletion) |

A estimativa de entrada da resposta usa a codificação `cl100k_base` do
`tiktoken` e inclui texto de sistema, pergunta, rótulos, escape de JSON, texto
das fontes, histórico, schema da resposta e uma reserva de formatação de 64
tokens. O schema da resposta é contado separadamente, a menos que já faça parte
das instruções de sistema. Tokenizers e formatos de transmissão dos provedores
podem variar; portanto, a contagem não é exata para o lado do provedor. A última
passagem de uma fonte pode ser truncada. O contexto do modelo/servidor precisa
comportar os limites de entrada e saída, incluindo o raciocínio. Consulte
[padrões definidos no código](configuration.md#code-defaults) para as
configurações correspondentes.

## Fora do escopo {#out-of-scope}

O RAG-MTST não é um gerenciador de documentos de uso geral nem um serviço de
chat multiusuário. Os itens a seguir não são implementados:

- Aquisição de fontes por URL, OCR automático e fallback visual ou de provedor.
- Identidade por usuário, roles, limites de requisição ou autorização por coleção.
- Busca entre coleções; cada conversa pertence a uma única coleção.
- Retenção automática além da limpeza de exclusão pendente, reversão da exclusão
  imediata de fontes ou limpeza geral de arquivos órfãos.
- Respostas em streaming, filas de interações, idempotency keys e novas tentativas
  automáticas.
- Reescrita de consultas com base no histórico, resumos do histórico, reranking e
  modo de resposta somente com excertos.
- Comandos de CLI para conversas, exclusão de fontes, renomeação/exclusão de
  coleções ou alterações de vínculos; substituições de modelo por requisição.
- Garantias de qualidade para digitalizações, tabelas, gráficos ou suporte a
  citações.