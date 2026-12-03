# Solução de problemas

Comece com `uv run rag status` para verificar a stack local e use
`uv run rag job JOB_ID` ou `GET /jobs/{job_id}` para consultar a ingestão. Ao
relatar um problema, siga as [orientações para relatar problemas com segurança](../concepts/security.md#reporting-issues).

## Configuração e serviços locais {#setup-and-local-services}

| Sintoma | O que fazer |
| --- | --- |
| `uv` não encontrado | Instale o uv e reabra o terminal para atualizar `PATH` |
| `rag` não funciona sem `uv run` | Use `uv run rag`; o comando simples `rag` funciona quando o `.venv` do projeto está ativo ou depois da instalação opcional da ferramenta |
| Docker indisponível | Inicie o daemon/Desktop do Docker e confirme que `docker compose version` funciona |
| `rag start` cria `.env` ou informa configurações ausentes | Comportamento esperado na primeira execução; preencha `OPENAI_API_KEY` e `RAG_GENERATION_MODEL` e execute novamente |
| PostgreSQL não inicia ou não fica saudável | Verifique o status do serviço Docker e se a porta local 5432 já está em uso; o gerenciador controla somente o banco local padrão |
| Worker não fica pronto | Execute `uv run rag status` e consulte `.rag-data/local-runtime/worker.log` |
| Alterações no schema inicial não foram reaplicadas pela migration | Revisões já registradas não são executadas novamente; planeje as alterações de schema explicitamente |

Não execute `docker compose down --volumes` nem uma limpeza global do Docker como
diagnóstico. Use `rag reset` somente para apagar dados de desenvolvimento de
forma deliberada; consulte [ciclo de vida local](../reference/cli.md#local-lifecycle).

## Ingestão {#ingestion}

| Sintoma | O que fazer |
| --- | --- |
| Job permanece pendente | Confirme que o worker está em execução e pronto, com o mesmo banco de dados e diretório de staging usados pelo processo que enviou o arquivo |
| Coleção não encontrada (erro da CLI ou HTTP 404) | [Crie a coleção primeiro](ingest.md#create-a-collection); `rag start` não cria coleções. A CLI aceita nome, UUID ou prefixo de UUID; caminhos HTTP recebem o UUID |
| CLI encontra várias coleções correspondentes | O nome é compartilhado; execute novamente com um dos prefixos de ID listados ([`--collection`](../reference/cli.md#commands)) |
| Fonte ou conversa retorna 404 na coleção | A fonte não pertence a essa coleção ou a conversa pertence a outra coleção |
| Upload, vínculo de fonte ou busca não lexical retorna 409 para o modelo de embeddings | A coleção usa outro provedor/modelo de embeddings; use busca lexical ou [crie uma nova coleção](providers.md#change-embedding-models-safely) |
| Fonte mostra uma data `delete_after` | Nenhuma coleção contém a fonte; [adicione-a a uma coleção](ingest.md#add-or-remove-a-source-in-a-collection) antes dessa data para mantê-la |
| Job falhou | Leia o erro do job, corrija a causa e [envie o original novamente](ingest.md#recover-failed-or-interrupted-jobs) |
| Parser nativo rejeita um PDF digitalizado | Configure a [extração visual](providers.md#enable-visual-extraction) explicitamente; não há fallback para OCR |
| Conversão visual do Office falha | Verifique o conversor opcional; o parsing nativo não precisa dele |
| Exclusão de fonte retorna 409 | Há um job pendente ou em execução, ou uma entrada em staging ainda precisa ser limpa. Verifique o status do job e os logs; tente excluir novamente após concluir o processamento e a limpeza |

## Busca e respostas {#search-and-answers}

| Sintoma | O que fazer |
| --- | --- |
| Nenhuma passagem correspondente | Primeiro, indexe um documento na coleção; um `rag reset` anterior exclui o índice |
| Busca vetorial retorna 409 após trocar o modelo de embeddings | Comportamento esperado; crie [uma nova coleção](providers.md#change-embedding-models-safely) para o novo modelo |
| Busca `window` retorna mais resultados que `limit` | Comportamento esperado: `limit` conta seeds; consulte [métodos de busca](../concepts/retrieval.md#search-methods) |
| Resposta sem citações | Uma lista vazia de citações estruturadas é válida, mas deixa a resposta sem citações |
| Erro de provedor ou modelo (HTTP 502) | Verifique a chave, o acesso ao modelo, o endpoint, a rede, os timeouts e as configurações de cobrança |

## HTTP e conversas {#http-and-conversations}

| Sintoma | O que fazer |
| --- | --- |
| HTTP 401 | Envie `Authorization: Bearer <RAG_API_KEY>`; não registre tokens nos logs |
| HTTP 409 em uma interação ou exclusão de conversa | Já existe uma interação ativa; aguarde em vez de enviar requisições simultâneas |
| Cliente atinge timeout durante uma interação | [Leia o histórico antes de repetir a requisição](conversations.md#concurrent-turns-and-retry-behavior); o servidor pode ter confirmado a interação |
