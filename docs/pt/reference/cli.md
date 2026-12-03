# CLI

O comando instalado `rag` e `python -m app.cli` chamam diretamente as funções da
aplicação. Eles não usam HTTP nem exigem `RAG_API_KEY`. Cada operação exige
acesso ao banco de dados, ao provedor e às entradas compartilhadas conforme
necessário.

```text
rag [--data-dir PATH] COMMAND
```

`--data-dir` vem antes do subcomando e precisa corresponder ao caminho de
staging do worker. Comandos de ciclo de vida rejeitam essa opção; em vez dela,
defina `RAG_DATA_DIR` em `.env` antes de iniciar, use configurações
consistentes e reinicie o worker após alterações. Consulte `rag --help` ou
`rag COMMAND --help`.

## Ciclo de vida local {#local-lifecycle}

Em um checkout do código-fonte, use `uv run rag ...`; o uv prepara o ambiente do
projeto automaticamente. Ativar `.venv` ou instalar opcionalmente com
`uv tool install --editable .` também disponibiliza o comando `rag`. A CLI lê
o `.env` do checkout sem substituir variáveis já exportadas no shell. Caminhos
relativos de `RAG_DATA_DIR` são resolvidos a partir do checkout, mantendo a CLI
e o worker local alinhados. Argumentos relativos de `--data-dir` usam o
diretório de trabalho atual.

| Comando | Comportamento |
| --- | --- |
| `rag start` | Verifica a configuração, inicia somente o PostgreSQL no Docker, aplica migrations, inicia um worker no host e aguarda até ele ficar pronto |
| `rag status` | Informa se o PostgreSQL local e o worker em segundo plano estão prontos |
| `rag stop` | Interrompe o worker em segundo plano e o PostgreSQL local; mantém o conteúdo do banco, conversas, originais, `.env` e caches dos modelos |
| `rag reset` | Interrompe os serviços e exclui os volumes do banco do projeto Compose local, conteúdo indexado e conversas após a confirmação `RESET`; mantém originais, `.env` e caches dos modelos |
| `rag reset --yes` | Faz a mesma exclusão sem pedir confirmação; use somente de forma deliberada |

Reserve `reset` para **dados de desenvolvimento que podem ser descartados de
forma deliberada**, não para diagnóstico rotineiro. Depois, execute `rag start`
e reindexe os arquivos originais. Não use `docker compose down --volumes` nem
uma limpeza global do Docker para esse fim.

O gerenciamento do ciclo de vida local exige Docker Compose e Linux, macOS ou
WSL. Ele gerencia o banco padrão em `127.0.0.1:5432` e usa um nome de projeto
Compose dedicado. A API HTTP e os serviços implantados são iniciados e
gerenciados separadamente. Na primeira execução, `rag start` cria um modelo de
`.env` se o arquivo não existir e solicita credenciais/configurações de modelo
antes de iniciar os serviços. Os logs do worker ficam em
`.rag-data/local-runtime/worker.log`. O gerenciador de ciclo de vida exige um
checkout do código-fonte; wheels instaladas sem checkout ainda podem executar
comandos comuns contra um backend gerenciado separadamente.

## Comandos {#commands}

| Comando | Finalidade | Opções |
| --- | --- | --- |
| `rag collection create NAME` | Criar uma coleção no espaço de embeddings configurado | Argumento com o nome |
| `rag collection list` | Exibir UUIDs, nomes e provedor/modelo de embeddings das coleções | Nenhuma |
| `rag sources list` | Exibir fontes de qualquer coleção ou sem coleção, da mais recente para a mais antiga | `--pending-deletion` |
| `rag add FILE` | Enfileirar a ingestão; aguarda por padrão | `--collection NAME\|ID`, `--reindex`, `--no-wait`, `--extraction-method parser\|visual` |
| `rag job JOB_ID` | Inspecionar um job de ingestão | Argumento UUID |
| `rag search QUERY` | Exibir passagens recuperadas | `--collection NAME\|ID`, `--limit N`, `--method METHOD`, `--window N`, `--assembly document\|score` |
| `rag ask QUESTION` | Gerar texto e exibir referências reconhecidas | Mesmas opções de `search` |

`add`, `search` e `ask` exigem `--collection`: nome exato e sensível a
maiúsculas/minúsculas de uma coleção existente, seu UUID ou um prefixo de UUID
com pelo menos quatro caracteres. Nomes podem se repetir; se um nome corresponder
a várias coleções, o comando termina com código `1` e as lista pelo prefixo de
ID de oito caracteres e pela data de criação. Execute novamente com um prefixo.
Uma referência desconhecida termina com código `1` e sugere
`rag collection create NAME`; não há [coleção padrão](../concepts/data-model.md#collections).
A opção não restringe a API nem o worker. Os comandos de listagem exibem no
máximo 100 itens. Renomear/excluir coleções e adicionar/remover fontes de uma
coleção são operações disponíveis somente por HTTP.

`METHOD`: `cosine`, `window`, `lexical`, `hybrid`. `limit` > 0; `window` ≥ 0.
Consulte [padrões](configuration.md#retrieval) e [semântica de busca/assembly](../concepts/retrieval.md#search-methods).
Coloque entre aspas consultas com várias palavras e caminhos com espaços.

## Ingestão {#ingestion}

`add` prepara a entrada em staging e envia um job durável. Um worker separado
precisa estar em execução, mesmo quando a CLI aguarda. `--no-wait` retorna após
o envio. Se o conteúdo do arquivo, o provedor/modelo de embeddings e o perfil de
extração corresponderem a uma fonte já indexada, `add` vincula essa fonte à
coleção selecionada sem criar um job. A CLI informa que a fonte já está
indexada. Se o perfil de extração for diferente, use `--reindex`; consulte
[identidade e reutilização de fontes](../concepts/data-model.md#sources-and-identity).
`--reindex` substitui deliberadamente os chunks e embeddings
([reindex](../concepts/data-model.md#reindexing)). `--extraction-method` usa
`parser` por padrão; `visual` exige ferramentas configuradas e um modelo de visão.

`job` exibe o status/etapa e qualquer erro sanitizado. Retorna um código de
falha para jobs com falha; jobs `pending`, `running` ou `completed` retornam
sucesso. Ctrl+C durante `add` interrompe a espera, não o job já aceito.

## Busca e respostas {#search-and-answers}

`search` exibe o título da fonte, índice do chunk começando em zero, score ou
rótulo `context` e texto da passagem. Na busca `window`, `context` identifica um
chunk vizinho adicionado ao redor de um seed; esse vizinho não tem score de
similaridade próprio. Sem resultados, a CLI exibe uma mensagem correspondente.
`ask` exibe o texto gerado e, quando disponíveis, referências reconhecidas com
identificação da fonte e do chunk. A CLI não tem comando para conversas, para
excluir fontes ou para substituir o provedor/modelo por flag; configure o
ambiente ou use a [API HTTP](http.md). Exemplos por tarefa estão nos
[guias](../guides/ingest.md).

## Códigos de saída {#exit-codes}

| Código | Significado |
| --- | --- |
| `0` | Sucesso, entrada sem alterações, envio bem-sucedido ou job inspecionado sem falha |
| `1` | Falha tratada de I/O, entrada/configuração, banco de dados, embedding, geração ou job |
| `2` | Erro no parsing dos argumentos ou comando ausente |
| `130` | Interrupção durante a espera; o worker ainda pode processar o trabalho aceito |
