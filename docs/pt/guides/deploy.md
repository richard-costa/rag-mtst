# Implantação

O supervisor local `rag start` é um recurso de conveniência para desenvolvimento.
Esta página lista os componentes necessários para uma implantação; os limites
de confiança e as responsabilidades sobre os dados estão em
[segurança e privacidade](../concepts/security.md).

## Componentes e requisitos de implantação {#deployment-components-and-requirements}

| Componente | Requisito |
| --- | --- |
| Serviço FastAPI | Runtime Python com `app.api.main:app` e configuração do token compartilhado HTTP |
| Worker de ingestão | Processo separado de longa duração, iniciado com `python -m app.worker` |
| PostgreSQL | PostgreSQL 17 com pgvector e migrations do schema |
| Diretório de entrada em staging | Compartilhado e acessível pela API e pelo worker no **mesmo caminho** |
| Configuração | Mesmas configurações de banco e staging para API e worker; credenciais dos provedores quando necessárias. Não há configuração de coleção: um worker processa jobs de todas as coleções |
| Conversor opcional | unoserver/LibreOffice para extração visual explícita de DOCX/PPTX |
| Frontend opcional | A demo no navegador serve para desenvolvimento e não faz parte do artefato do backend |

Gere a **imagem do backend sem a demo** com o Dockerfile multistage atual:

```bash
docker build --target app -t rag-mtst:backend .
```

A imagem, por si só, não inicia PostgreSQL, migrations nem o worker. `compose.yaml`
é uma configuração de referência sem hardening: publica `8000:8000` e usa
credenciais de banco de exemplo. Não exponha o serviço diretamente em redes não
confiáveis. Um serviço vinculado a `0.0.0.0` escuta em todas as interfaces de
rede do contêiner. Configure HTTPS e controles de acesso no gateway ou host e
restrinja o acesso à rede com regras de firewall.

## Serviços do Compose {#compose-services}

A configuração de referência do Compose define cinco serviços:

| Serviço | Função | Ciclo de vida |
| --- | --- | --- |
| `db` | PostgreSQL + pgvector, incluindo a fila durável de jobs de ingestão | Longa duração; armazena os dados do banco em `postgres-data` |
| `migrate` | Executa `alembic upgrade head` | Execução única; aguarda o `db` ficar saudável e encerra após aplicar as migrations |
| `app` | API HTTP FastAPI | Longa duração; inicia após a conclusão bem-sucedida de `migrate` |
| `worker` | Assume jobs de ingestão e supervisiona subprocessos por job | Longa duração; inicia após `migrate`, em um contêiner separado de `app` |
| `office` | Conversão unoserver/LibreOffice para extração visual explícita de DOCX/PPTX | Serviço opcional de longa duração; ativado pelo profile `office`, não inicia por padrão |

O Compose aguarda o banco ficar saudável, executa as migrations e depois inicia
a API e o worker. A API e o worker não aguardam um pelo outro. Eles compartilham
a configuração de build da aplicação e montam o volume `rag-data` em
`/app/.rag-data`, para acessarem as entradas em staging pelo mesmo caminho. Os
dados do banco ficam separados em `postgres-data`.

`rag start` inicia o contêiner local do PostgreSQL, aplica as migrations a
partir do host e inicia o worker de ingestão no host. Para executar a API e o
worker em contêineres, use a configuração de referência do Compose acima.
Consulte [limites entre componentes](../contributing/internals.md#component-boundaries)
e [endereços dos contêineres](../reference/configuration.md#container-addresses).

## Antes de expor a API {#before-exposing-the-api}

Revise o [limite de confiança](../concepts/security.md#trust-boundary): há um
bearer token compartilhado para todas as coleções, rotas públicas de schema e
nenhum limite de requisições. Um gateway precisa autorizar as coleções e rotas
que cada cliente pode usar. Configure TLS, controle de acesso à rede e limites
de custo/abuso à frente do serviço. Se algo falhar, consulte
[solução de problemas](troubleshoot.md).
