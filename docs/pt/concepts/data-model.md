# Modelo de dados e ciclo de vida

Esta página explica o que o RAG-MTST armazena, como os registros se relacionam
e o que ocorre quando são alterados ou excluídos. A maioria dos registros usa
UUIDs gerados pelo servidor. O vínculo entre uma coleção e uma fonte é
identificado pelo ID da coleção e pelo ID da fonte em conjunto. Nomes, nomes de
arquivos e referências são rótulos descritivos. O schema oficial está em
`migrations/versions/0001_initial.py`.

## Entidades {#entities}

O diagrama mostra somente as chaves e as colunas de identificação.

```mermaid
---
config:
    er:
        useMaxWidth: true
---
erDiagram
    direction TB
    collections ||--o{ collection_sources : contém
    sources ||--o{ collection_sources : "aparece em"
    collections ||..o{ conversations : delimita
    sources ||..o{ chunks : contém
    sources ||..o{ ingestion_jobs : acompanha
    ingestion_jobs ||--o| ingestion_job_inputs : possui
    conversations ||..o{ messages : contém

    collections {
        uuid id PK
        text name "indexado, não exclusivo"
        text embedding_provider
        text embedding_model
    }
    collection_sources {
        uuid collection_id PK, FK
        uuid source_id PK, FK
        timestamptz added_at
    }
    sources {
        uuid id PK
        text content_hash
        text embedding_provider
        text embedding_model
        text reference
        timestamptz delete_after "exclusão pendente"
    }
    chunks {
        uuid id PK
        uuid source_id FK
        integer chunk_index
        vector embedding
        tsvector search_vector "gerado"
    }
    ingestion_jobs {
        uuid id PK
        uuid source_id FK
        text status
        uuid claim_token
    }
    ingestion_job_inputs {
        uuid job_id PK, FK
        text input_path "caminho do arquivo temporário"
    }
    conversations {
        uuid id PK
        uuid collection_id FK
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        integer sequence
        jsonb citations "snapshots salvos"
    }
```

| Tabela | Finalidade |
| --- | --- |
| `collections` | Grupos nomeados de fontes com provedor/modelo de embeddings fixos |
| `collection_sources` | Relação entre coleções e fontes |
| `sources` | Identidade compartilhada da fonte, espaço de embeddings, referência descritiva de origem e data de exclusão pendente |
| `chunks` | Texto extraído, metadados, embeddings e texto indexado para busca |
| `ingestion_jobs` | Status durável, progresso, propriedade e heartbeats |
| `ingestion_job_inputs` | Caminho temporário do arquivo e configuração enfileirada não secreta |
| `conversations` | Registros de conversa pertencentes a uma coleção |
| `messages` | Interações ordenadas e snapshots de citação salvos |

As foreign keys usam `ON DELETE CASCADE`[^cascade]. Chunks e jobs pertencem às
fontes, não às coleções; uma fonte se relaciona com coleções somente por meio de
`collection_sources`. As constraints de unicidade incluem
`sources(content_hash, embedding_provider, embedding_model)`,
`chunks(source_id, chunk_index)` e `messages(conversation_id, sequence)`.
Um [índice único parcial][^partial-index] permite no máximo um job pendente ou
em execução por fonte.

[^cascade]: O PostgreSQL exclui as linhas que fazem referência à linha excluída. Neste schema, excluir uma fonte também exclui seus chunks e jobs.

[^partial-index]: Um índice único parcial aplica unicidade somente às linhas que atendem a uma condição. Aqui, limita cada fonte a um job pendente ou em execução.

## Coleções {#collections}

Uma coleção é um grupo nomeado de fontes. Ela é criada explicitamente
(`rag collection create NAME` ou `POST /collections`); não há coleção padrão e
`rag start` não cria nenhuma. Seu UUID nunca muda.

O nome é um rótulo de exibição que pode ser alterado; não identifica a coleção.
Várias coleções podem ter o mesmo nome, e renomear uma coleção preserva seu UUID,
suas fontes e suas conversas. Os nomes diferenciam maiúsculas de minúsculas,
precisam ter conteúdo, podem ter até 255 caracteres e não podem conter
caracteres de controle nem espaços no início ou no fim. Barras são permitidas
porque os nomes não aparecem em caminhos. Os caminhos HTTP recebem o UUID;
`GET /collections?name=NAME` retorna todas as coleções com esse nome. A CLI
também aceita nomes e prefixos de UUID; consulte
[`--collection`](../reference/cli.md#commands).

Buscas, respostas e conversas usam exatamente uma coleção; não há busca entre
coleções. Uma coleção não é um limite de controle de acesso; consulte o
[limite de confiança](security.md#trust-boundary).

## Fontes e identidade {#sources-and-identity}

A mesma fonte pode pertencer a várias coleções. Cada linha de fonte tem um UUID;
o RAG-MTST deduplica o conteúdo de arquivos usando esta tupla:
`(SHA-256(file_bytes), embedding provider, embedding model)`:

- No mesmo espaço de embeddings, um nome de arquivo diferente para bytes
    idênticos não cria outra fonte.
- Bytes diferentes criam uma nova fonte, não uma versão da fonte existente.
- Ao enviar bytes já indexados no espaço de embeddings da coleção, com um
    [perfil de extração](indexing.md#extraction-methods-and-reuse-rules)
    correspondente, para esta ou outra coleção, o sistema somente vincula a fonte
    à coleção; nenhum job, extração ou chamada de embedding é iniciado.

`sources.reference` é um metadado descritivo de origem (atualmente, o nome do
arquivo), não uma identidade nem uma instrução para buscar conteúdo; consulte o
[contrato de referência](../reference/http.md#citations-and-references). Os
bytes originais não são arquivados: as entradas em staging são temporárias,
portanto mantenha os originais em outro local.

## Espaços de embeddings {#embedding-spaces}

Cada coleção define, na criação, o provedor e o modelo de embeddings do
servidor; eles não mudam. O envio de arquivos, a inclusão de uma fonte e as
buscas não lexicais são recusados (HTTP 409, `EmbeddingSpaceMismatch` em Python)
quando o provedor/modelo do servidor ou da fonte difere do definido pela
coleção. Assim, vetores de modelos diferentes não são combinados. A busca
lexical continua disponível.

A coluna de vetores aceita dimensões diferentes; as tags de provedor/modelo
separam os espaços de embeddings. Revisões do modelo ou implantações de endpoint
que mantêm o mesmo nome **não** são rastreadas; faça reindex deliberadamente
após essas alterações. Um provedor/modelo diferente exige uma nova coleção;
consulte [como trocar modelos de embeddings](../guides/providers.md#change-embedding-models-safely).

## Reindex {#reindexing}

O reindex é explícito; índices existentes nunca são reconstruídos
automaticamente. Ele mantém o ID da fonte e substitui atomicamente os chunks e
vetores da fonte em todas as coleções a que ela pertence. A substituição bem-
sucedida altera os IDs dos chunks; se o reindex falhar, os chunks anteriores
continuam disponíveis para busca. O processo pode repetir chamadas pagas de
embedding ou extração visual.

Faça reindex após alterar perfis de extração ou configurações de chunking, ou
após uma mudança de implantação/revisão de embeddings que mantenha o mesmo nome
de modelo. Envios duplicados sem `reindex` não reconstruem os vetores. Não há
versões históricas dos índices.

## Jobs de ingestão {#ingestion-jobs}

Um job pertence à sua fonte, e um único worker processa jobs de todas as
coleções. Quando a indexação termina, todas as coleções que contêm a fonte
podem usá-la.

```mermaid
---
config:
  state:
    useMaxWidth: false
---
stateDiagram-v2
	[*] --> pending: Envio aceito
	pending --> running: Worker assume o job
	running --> completed: Substituição do índice e conclusão do job confirmadas
	running --> failed: Erro, timeout ou interrupção
	completed --> [*]
	failed --> [*]
```

Etapas em execução: `extracting`, `chunking`, `embedding` e `storing`. Envios
ativos correspondentes reutilizam o job existente; envios ativos conflitantes
são rejeitados. Jobs com falha ou interrompidos nunca são repetidos
automaticamente, pois chamadas a provedores podem gerar custos; um novo envio
cria outro job. Cada job tem no máximo um registro de entrada em staging, que é
limpo após o encerramento. A execução do worker está descrita em
[arquitetura interna](../contributing/internals.md#ingestion-guarantees).

## Conversas e mensagens {#conversations-and-messages}

Uma conversa pertence a uma coleção, e cada interação recupera dados somente
dela. As mensagens seguem a ordem de `sequence`; uma interação bem-sucedida
confirma as mensagens de user e assistant em conjunto. Mensagens de assistant
salvam snapshots de citação em JSONB, não referências ativas a chunks; por isso,
reindexar ou excluir uma fonte não altera as evidências salvas. Consulte a
[semântica das conversas](retrieval.md#prompt-budget-for-conversation-history).

## Exclusão {#deletion}

| Ação | Efeito |
| --- | --- |
| Remover uma fonte de uma coleção | Exclui somente esse vínculo; as outras coleções mantêm a fonte |
| Excluir uma coleção | Exclui suas conversas e vínculos, mas não suas fontes; a operação é recusada enquanto houver uma interação em execução na coleção |
| Excluir uma fonte | Imediato: remove a fonte de todas as coleções, junto com seus chunks e histórico de jobs; a operação é recusada enquanto houver um job pendente ou em execução ou uma entrada em staging; não há como desfazer |
| Excluir uma conversa | Exclui todas as mensagens; a operação é recusada enquanto uma interação estiver em execução; não há como desfazer |

Qualquer uma dessas operações que deixe uma fonte sem coleções a coloca em
[exclusão pendente](#pending-deletion). A exclusão nunca altera snapshots de
citação salvos.

### Exclusão pendente {#pending-deletion}

Quando uma fonte é removida da última coleção, `delete_after` recebe uma data
30 dias adiante. O trigger do banco de dados
`collection_sources_schedule_unlinked` define essa data para toda remoção,
inclusive as causadas pela exclusão de uma coleção ou por SQL direto. O prazo de
30 dias é fixo.

Se a fonte for adicionada novamente a uma coleção, ou se o mesmo arquivo for
enviado antes dessa data, `delete_after` é limpo e a fonte é mantida. Depois
desse prazo, uma consulta do worker a exclui, a menos que haja ingestão ativa ou
entrada em staging. Liste as fontes pendentes com `rag sources list
--pending-deletion` ou `GET /sources?pending_deletion=true`.

Não há outra política automática de retenção nem uma limpeza geral de arquivos
órfãos.
