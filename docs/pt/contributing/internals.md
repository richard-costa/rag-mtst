# Arquitetura interna

Limites de implementação e garantias de consistência para quem contribui com o
projeto. Os registros e as regras de ciclo de vida estão no
[modelo de dados](../concepts/data-model.md); o mapa de módulos está em
[desenvolver e testar](develop.md#code-ownership-map).

## Limites entre componentes {#component-boundaries}

A CLI chama diretamente as funções de funcionalidades; o FastAPI expõe essas
mesmas funções. O PostgreSQL fornece armazenamento e a fila durável; um worker
separado executa os jobs. O sistema não usa broker, ORM nem framework de
service/repository. Consulte os [limites do pacote HTTP](develop.md#http-package-boundaries).

```mermaid
---
config:
    flowchart:
        useMaxWidth: true
---
flowchart TB
    subgraph db["db: PostgreSQL + pgvector"]
        queue[(Fila de jobs de ingestão)]
        documents[(Fontes e chunks indexados)]
    end
    migrate["migrate: Configuração única do schema"] -.->|Aplica o schema| db
    http[Cliente HTTP] --> api["app: FastAPI"]
    cli[CLI local] --> submission[Envio para ingestão]
    api --> submission
    submission --> queue
    submission --> staging[Diretório de entrada compartilhado]
    queue --> worker["worker: Supervisor de ingestão"]
    staging --> worker
    worker --> indexing["Processo filho por job: extração, chunking, embeddings"]
    indexing --> documents
    indexing -.->|Somente conversão visual de DOCX/PPTX| office["office: Conversor opcional"]
    api --> retrieval[Recuperação]
    cli --> retrieval
    documents -->|Janelas de chunks ordenados| retrieval
    retrieval --> context[Contexto limitado]
    context --> generation[Geração da resposta]
    generation --> answer[Resposta + citações]
```

**Desenvolvimento local:** `rag start` gerencia o PostgreSQL no Docker e inicia
o worker no host. Os processos filhos de cada job também rodam no host. Quando
necessária, a API é iniciada separadamente no host. A CLI, a API e o worker
compartilham o diretório local de staging.

**Configuração de referência do Compose:** `app` (a API) e `worker` rodam em
contêineres separados, com a mesma configuração de build da aplicação. O worker
de longa duração inicia um processo filho supervisionado para cada job de
ingestão que assume; esses processos rodam dentro do contêiner do worker. A API
envia jobs duráveis ao PostgreSQL, e os dois contêineres acessam as entradas em
staging pelo volume compartilhado `rag-data`. Consulte os
[serviços do Compose](../guides/deploy.md#compose-services) para ver os serviços,
volumes e a ordem de inicialização.

**Backend implantado:** A API e o worker precisam acessar as entradas em staging
pelo **mesmo caminho no sistema de arquivos**. A equipe de infraestrutura é
responsável pelo armazenamento compartilhado, conectividade com o banco,
supervisão dos processos e ingress. A imagem padrão do backend não inclui a
demo educacional no navegador.

Chamadas Python também podem executar funções de indexação diretamente, sem
enviar um job assíncrono. Consulte a [API Python](../reference/python.md#ingestion).

## Garantias de ingestão {#ingestion-guarantees}

O envio grava a entrada completa em staging e, em seguida, registra em uma
transação a fonte, seu vínculo com a coleção, o job, o perfil de extração e as
configurações não secretas. As credenciais são fornecidas pelo worker durante a
execução.

O worker assume jobs pendentes atomicamente usando um token de propriedade e
executa cada um em um processo filho supervisionado. Heartbeats detectam
execuções interrompidas; um heartbeat expirado faz o job falhar em uma consulta
posterior (consulte [limites do worker](../reference/limits.md#worker-and-model-context)).
Reivindicações revogadas ou expiradas não podem confirmar o job de outro worker.
Cada consulta executa, nesta ordem: marca jobs expirados como falha, limpa
entradas em staging concluídas, elimina fontes cujo prazo de exclusão pendente
venceu e então assume um job.

O worker prepara o **índice substituto completo** antes de iniciar uma transação
que insere os chunks substitutos e marca como concluído o job que lhe pertence.
Assim, se o reindex falhar, os chunks anteriores continuam disponíveis para
busca.

Entradas de jobs encerrados são removidas; consultas posteriores repetem a
limpeza quando necessário. Um caminho de entrada registrado fora do diretório
de staging nunca é excluído: a limpeza registra o ID do job e remove a
referência, evitando interromper o worker ou bloquear a exclusão da fonte. Se
o resultado da gravação do envio no banco for incerto, pode restar um arquivo
sem referência, em vez de arriscar excluir uma entrada aceita.

## Transações e locks {#transactions-and-locking}

Operações de banco recebem explicitamente um handle `Database`, em vez de usar
um gateway central de persistência. A transação pertence ao fluxo que precisa
de atomicidade; a conclusão de um job grava usando a conexão já aberta. A
aplicação não tem um pool de conexões global.

A exclusão de uma fonte bloqueia sua linha, usando o mesmo lock da submissão de
jobs, e é recusada enquanto houver um job pendente/em execução ou uma entrada em
staging no disco. A exclusão em cascata remove chunks, jobs e entradas de job em
conjunto; assim, não há disputa com o worker nem arquivos em staging conhecidos
que fiquem órfãos. Vincular uma fonte a uma coleção usa o mesmo lock de linha e
limpa `delete_after`; a limpeza de exclusões pendentes ignora linhas bloqueadas
e fontes com trabalho ativo ou entradas em staging, evitando excluir uma fonte
que está sendo adicionada novamente.

## Transações de conversa {#conversation-transactions}

Cada interação bloqueia a linha da conversa dentro da coleção. `NOWAIT` faz a
requisição retornar imediatamente se outra interação já tiver o lock; ela não
aguarda em uma fila. Uma conversa inexistente ou pertencente a outra coleção
retorna **404**; uma conversa que já esteja processando uma interação retorna
**409**. A exclusão usa o mesmo lock e também retorna 409, em vez de remover uma
conversa durante uma interação. Excluir uma coleção aplica o mesmo
comportamento às conversas dela. O lock permanece até o fim da recuperação e da
geração do modelo; chamadas longas ao provedor também mantêm uma conexão com o
banco ocupada.

```mermaid
---
config:
    sequence:
        useMaxWidth: true
---
sequenceDiagram
    actor Cliente
    participant API
    participant DB as PostgreSQL
    participant Answer as Recuperação e geração
    Cliente->>API: Envia pergunta na conversa
    API->>DB: Inicia transação e bloqueia a conversa com NOWAIT
    Note over API,DB: Conversa ausente retorna 404 e conversa ocupada retorna 409
    DB-->>API: Histórico recente de mensagens
    Note over API,DB: Conexão e lock permanecem ativos
    API->>Answer: Pergunta atual + histórico recente
    alt Resposta gerada com sucesso
        Answer-->>API: Resposta + snapshots de citação
        API->>DB: Insere as duas mensagens e confirma a transação
        API-->>Cliente: Resposta, resultados e citações
    else Falha na geração ou cancelamento da tarefa
        API->>DB: Reverte a transação sem salvar nenhuma mensagem
    end
```

As duas mensagens e os snapshots de citação são confirmados atomicamente; uma
falha ou cancelamento reverte ambos. Consulte o [limite do histórico](../concepts/retrieval.md#prompt-budget-for-conversation-history)
para entender a semântica de recuperação e geração.

**Um timeout no cliente não comprova o cancelamento no servidor.** A interação
pode ter sido confirmada depois que o cliente se desconectou; consulte
[recuperação de conversas](../guides/conversations.md#concurrent-turns-and-retry-behavior).
