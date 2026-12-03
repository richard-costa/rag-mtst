# Usar conversas

Use a API HTTP autenticada para armazenar pares de perguntas e respostas
bem-sucedidos. `/ask` não armazena dados; um serviço que mantém o próprio
histórico pode [enviá-lo a `/ask`](#supplying-externally-managed-conversation-history).
A CLI e a demo não têm interface de conversa. Configure a geração e indexe o
material relevante antes de começar.

## 1. Criar uma conversa {#create-a-conversation}

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/collections/COLLECTION_ID/conversations \
  -H "Authorization: Bearer $RAG_API_KEY"
```

A resposta 201 contém um `id`. Use-o no lugar de `CONVERSATION_ID` abaixo. A
requisição de criação não tem corpo nem identidade de usuário; uma conversa
nova começa com o histórico vazio. Ela pertence à coleção indicada no caminho
(`COLLECTION_ID` é seu UUID; consulte [criar uma coleção](ingest.md#create-a-collection)).
Cada interação recupera dados somente dessa coleção, então use a mesma coleção
em todas as requisições. Excluir a coleção também exclui suas conversas.

## 2. Enviar uma pergunta {#submit-a-question}

```bash
curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID/messages \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"query":"When is the support desk open?","method":"lexical","limit":3}'
```

A resposta contém `answer`, `matches` recuperados e `citations`. Envie outra
pergunta para a mesma URL para que a geração considere o histórico. Formule
perguntas explícitas: a recuperação usa somente a consulta atual, não uma
consulta reescrita com base no histórico. Por exemplo, pergunte "Where is the
support desk?", não apenas "Where is it?".

Você pode usar as mesmas opções de recuperação e provedor/modelo de `/ask`. Envie
somente perguntas e opções aceitas: `history`, `role`, mensagens de assistant e
outros campos extras fornecidos pelo cliente são rejeitados.

## 3. Ler o histórico ou percorrê-lo por páginas {#read-or-page-through-history}

```bash
curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID/messages?limit=50' \
  -H "Authorization: Bearer $RAG_API_KEY"
```

Cada mensagem tem um número `sequence` que indica sua posição na conversa. A API
retorna primeiro a página mais recente e ordena as mensagens dessa página da
mais antiga para a mais nova. Para buscar mensagens anteriores, passe o menor
valor de `sequence` da página em `before`; o cursor é exclusivo. Por exemplo,
use `?limit=50&before=51`. A numeração das citações recomeça em cada resposta.
Consulte [paginação](../reference/http.md#pagination).

## 4. Listar e excluir conversas {#list-and-delete-conversations}

```bash
curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/conversations?limit=20' \
  -H "Authorization: Bearer $RAG_API_KEY"
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID/conversations/CONVERSATION_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

As conversas da coleção são listadas da mais recentemente atualizada para a mais
antiga; use `limit` e `offset` para percorrer as páginas.
`GET /collections/COLLECTION_ID/conversations/CONVERSATION_ID` retorna os
timestamps de uma conversa. A exclusão retorna 204; seus efeitos estão descritos
em [exclusão](../concepts/data-model.md#deletion).

## Interações simultâneas e comportamento ao repetir requisições {#concurrent-turns-and-retry-behavior}

Somente uma interação pode estar em execução por conversa. Uma interação
simultânea retorna 409 imediatamente, mesmo entre processos de API diferentes;
aguarde a interação ativa terminar antes de enviar outra. Outras conversas
podem ser processadas independentemente. IDs inexistentes e IDs de outra
coleção retornam 404.

Falhas tratadas e cancelamento da tarefa não deixam uma interação parcial: as
mensagens de user e assistant são confirmadas em conjunto, inclusive em
respostas sem fontes. Um timeout no cliente não cancela nem confirma o resultado
da interação. Antes de repetir a requisição, leia o histórico da conversa para
verificar se a interação já foi salva; repetir uma interação salva pode criar
uma duplicata e gerar outra cobrança de geração. Não há idempotency keys nem
tentativas automáticas, fila de interações ou streaming.

Consulte [limite do histórico no prompt e semântica das citações](../concepts/retrieval.md#prompt-budget-for-conversation-history).

## Enviar histórico de conversa gerenciado externamente {#supplying-externally-managed-conversation-history}

Se o serviço que faz as chamadas já armazena as conversas de seus usuários, não
use os endpoints de conversa; envie as interações recentes em cada requisição
`/ask`:

```bash
curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/ask \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"query":"Is the support desk open on weekends?",
       "history":[{"role":"user","content":"When is the support desk open?"},
                  {"role":"assistant","content":"Weekdays from 9 to 17."}]}'
```

Envie pares completos de user/assistant, do mais antigo para o mais recente
(regras dos campos em [convenções HTTP](../reference/http.md#search-and-answers)).
A API usa essa ordem ao montar o contexto, mas não armazena as mensagens nem
coordena requisições simultâneas. Seu serviço é responsável por montar e
armazenar o histórico e gerenciar a concorrência. A recuperação continua usando
somente `query`; formule perguntas de continuação explícitas.