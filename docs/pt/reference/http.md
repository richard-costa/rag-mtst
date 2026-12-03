# Convenções HTTP

Regras compartilhadas por todos os endpoints. Parâmetros, schemas de
requisição/resposta e status codes de cada endpoint estão na
[referência de endpoints](endpoints.md), que renderiza o mesmo documento
OpenAPI servido pela API em execução. Os recursos e seus ciclos de vida estão
definidos no [modelo de dados](../concepts/data-model.md).

## URL base e autenticação {#base-url-and-authentication}

URL base usada nos exemplos locais: `http://127.0.0.1:8000`. Todas as operações
da aplicação exigem `Authorization: Bearer <RAG_API_KEY>`; o token dá acesso a
todas as coleções (consulte o [limite de confiança](../concepts/security.md#trust-boundary)).
Não há respostas em streaming nem identidade por usuário.

A aplicação em execução serve os schemas completos em `/openapi.json`, Swagger
UI em `/docs` e ReDoc em `/redoc`. Essas rotas de schema não exigem token;
restrinja o acesso no proxy, se necessário. Consulte
[executar a API](../contributing/develop.md#run-the-api-alongside-the-local-manager)
e [configuração](configuration.md) para ver os pré-requisitos.

## Endpoints {#endpoints}

| Método | Caminho | Finalidade |
| --- | --- | --- |
| POST | `/collections` | Criar uma coleção (201) |
| GET | `/collections` | Listar coleções, opcionalmente pelo `name` exato |
| GET | `/collections/{collection_id}` | Consultar uma coleção |
| PATCH | `/collections/{collection_id}` | Renomear uma coleção |
| DELETE | `/collections/{collection_id}` | Excluir uma coleção (204) |
| GET | `/sources` | Listar todas as fontes ou somente as com exclusão pendente |
| GET | `/sources/{source_id}` | Consultar uma fonte |
| DELETE | `/sources/{source_id}` | Excluir uma fonte de todas as coleções (204) |
| GET | `/jobs/{job_id}` | Consultar o status de um job de ingestão |
| POST | `/collections/{collection_id}/sources/file` | Enviar um documento para indexação (202 ou 200 se não houve alteração) |
| GET | `/collections/{collection_id}/sources` | Listar as fontes da coleção |
| PUT | `/collections/{collection_id}/sources/{source_id}` | Adicionar uma fonte existente à coleção |
| DELETE | `/collections/{collection_id}/sources/{source_id}` | Remover uma fonte da coleção |
| POST | `/collections/{collection_id}/search` | Buscar passagens nas fontes |
| POST | `/collections/{collection_id}/ask` | Gerar uma resposta com citações |
| POST | `/collections/{collection_id}/conversations` | Criar uma conversa (201) |
| GET | `/collections/{collection_id}/conversations` | Listar conversas |
| GET | `/collections/{collection_id}/conversations/{conversation_id}` | Consultar uma conversa |
| DELETE | `/collections/{collection_id}/conversations/{conversation_id}` | Excluir uma conversa (204) |
| GET | `/collections/{collection_id}/conversations/{conversation_id}/messages` | Listar mensagens de uma conversa |
| POST | `/collections/{collection_id}/conversations/{conversation_id}/messages` | Gerar uma interação na conversa |

Exemplos organizados por tarefa estão nos [guias](../guides/ingest.md).

## IDs nos caminhos {#path-ids}

Todos os IDs nos caminhos são UUIDs. Rotas limitadas a uma coleção recebem o
UUID da coleção em `/collections/{collection_id}`; nomes nunca aparecem nos
caminhos. A autenticação é verificada primeiro (401); em seguida, um ID que não
seja UUID retorna 422 e um ID desconhecido retorna 404. Uma fonte ou conversa
fora da coleção solicitada também retorna 404.

## Paginação {#pagination}

Endpoints de listagem usam os mesmos parâmetros de paginação:

| Parâmetro | Padrão | Contrato |
| --- | --- | --- |
| `limit` | `50` | Inteiro entre 1 e 100 |
| `offset` | `0` | Quantidade não negativa de itens a pular |

Mensagens de conversa usam `before` em vez de `offset`. Passe o número
`sequence` de uma mensagem em `before` para solicitar mensagens anteriores; essa
mensagem fica fora dos resultados. Sem `before`, a API retorna a página mais
recente. As mensagens de cada página são ordenadas da mais antiga para a mais
nova.

## Comportamentos adicionais das respostas da API {#additional-api-response-behavior}

Comportamentos que não ficam evidentes nos schemas OpenAPI.

### Upload {#upload}

O upload usa `multipart/form-data`, uma parte `file` e um nome de arquivo; os
formatos aceitos estão em [formatos e limites](limits.md#document-formats). O
OpenAPI declara 202 como resposta padrão; 200 para arquivos sem alteração é uma
resposta adicional em runtime. Uma resposta de upload 202 indica que um job foi
enfileirado ou que um job ativo foi reutilizado; a indexação pode continuar em
andamento. Consulte `status_url` (`/jobs/{job_id}`) com o mesmo token. Quando o
upload retorna 200, o arquivo já foi indexado com um embedding space e perfil de
extração correspondentes. A API vincula a fonte existente à coleção sem criar
um job; `job_id` e `status_url` são nulos. Consulte
[identidade e reutilização de fontes](../concepts/data-model.md#sources-and-identity).
Jobs ativos conflitantes retornam 422. Falhas de extração/provedor após a
aceitação são informadas pelo job, não pela resposta do upload.

### Fontes e jobs {#sources-and-jobs}

`SourceDetailsResponse.title` é um rótulo de exibição derivado de `reference`;
`chunk_count` é zero antes da conclusão da primeira indexação; `delete_after` é
definido somente quando nenhuma coleção contém a fonte. Hashes de conteúdo e
vínculos com coleções não são retornados.

Em `JobResponse`, `stage`, progresso/contadores, erro e timestamps diferentes
do momento de criação podem ser nulos. Os erros são sanitizados; caminhos,
configurações, conteúdo, credenciais e claim tokens não são retornados.

### Busca e respostas {#search-and-answers}

Requisições de busca e resposta compartilham os campos de recuperação; valores
nulos ou omitidos usam os [padrões configurados](configuration.md#retrieval). A
busca lexical não chama embeddings; os outros métodos retornam 409 quando há
divergência entre o embedding space e a coleção. No modo `window`, `limit` conta
seeds, então a resposta pode conter mais resultados que `limit`; `score` é nulo
para vizinhos adicionados e não pode ser comparado entre métodos
([métodos de busca](../concepts/retrieval.md#search-methods)).

Requisições de resposta (`/ask` e interações de conversa) exigem configuração de
geração mesmo sem resultados. Informar `generation_provider` exige também
`generation_model`; consulte
[substituir o provedor em uma requisição](../guides/providers.md#override-one-answer-request).
O campo `history` de `/ask` aceita no máximo 20 mensagens `{role, content}`, da
mais antiga para a mais recente, em pares completos de `user`/`assistant` com
conteúdo não vazio. Uma pergunta isolada, ordem incorreta, conteúdo vazio,
roles desconhecidos ou campos extras retornam 422 antes de qualquer chamada ao
provedor. Interações de conversa rejeitam `history`, `role` e outros campos
extras: o servidor controla esse histórico.

`AskResponse.matches` contém todos os resultados originais da recuperação e
pode exceder o contexto limitado do modelo; `citations` contém somente
referências reconhecidas a passagens que foram fornecidas ao modelo. Sem
resultados, a resposta é uma mensagem fixa em inglês indicando que não há fontes,
com arrays vazios e sem chamada de geração. IDs de citação desconhecidos ou
texto de resposta vazio causam 502. O que uma citação estabelece está descrito
em [recuperação e respostas](../concepts/retrieval.md#citation-semantics-and-limitations).

### Citações e referências {#citations-and-references}

`content` da citação contém a passagem exata fornecida; a passagem final pode
ser encurtada e marcada como `truncated`. Citações salvas em mensagens de
conversa são snapshots: reindexar ou excluir a fonte depois não as altera.
Mensagens de user têm citações vazias.

`source_reference` (e `reference` de uma fonte) é um metadado descritivo de
origem, como nome de arquivo, URL ou identificador de registro externo. Ele não
é necessariamente único nem acessível, e o backend não o usa para buscar a
fonte. A ingestão atual de arquivos preenche esse campo com o nome do arquivo;
URLs ou IDs externos poderiam usar a mesma coluna sem mudanças no schema, mas
não há ingestão por URL ou por outros conectores. `source_title` é um rótulo de
exibição calculado: referências a arquivos usam o nome base; referências de
outros tipos são mantidas por inteiro.

## Erros {#errors}

| Status | Contrato |
| --- | --- |
| 401 | Credencial bearer ausente, malformada ou inválida; `WWW-Authenticate: Bearer` |
| 404 | Coleção, fonte, job ou conversa não encontrado; fontes e conversas fora da coleção solicitada também retornam esse status |
| 409 | Divergência de [embedding space](../concepts/data-model.md#embedding-spaces); tentativa de excluir uma fonte com job pendente/em execução ou entrada em staging; ou interação de conversa já em execução ([recuperação](../guides/conversations.md#concurrent-turns-and-retry-behavior)) |
| 422 | Validação da requisição (incluindo ID de caminho que não seja UUID ou nome de coleção inválido) ou erros tratados de entrada/configuração |
| 502 | Falhas tratadas de embedding/geração, incluindo saída gerada inválida |
| 500 | Falhas não tratadas, incluindo erros de banco de dados/infraestrutura |

Erros tratados da aplicação usam `{"detail":"..."}`; erros de validação do
FastAPI usam um array em `detail`. Erros de ambiente podem impedir a
inicialização. Falhas de provedor não acionam novas tentativas automáticas de
geração nem fallback silencioso para outro provedor. Repetir uma requisição do
cliente pode gerar cobranças novamente.