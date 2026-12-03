# Segurança e privacidade

O RAG-MTST está em pré-lançamento e deve ser implantado em ambientes onde as
chamadas à API são confiáveis. Antes da implantação, defina onde o serviço será
hospedado e quem será responsável pelo acesso à rede, HTTPS, secrets,
monitoramento, backups e retenção de dados. Consulte o
[guia de implantação](../guides/deploy.md) para conhecer os componentes
necessários.

## Limite de confiança {#trust-boundary}

A API HTTP usa um único bearer token compartilhado entre todas as coleções. Os
IDs de coleção determinam em qual coleção uma requisição faz buscas e acessa
conversas; eles não limitam quais coleções podem ser acessadas por quem possui o
token. As rotas `/collections`, `/sources` e `/jobs` operam entre coleções. As
fontes são compartilhadas e podem aparecer em várias coleções. Implantações que
precisam de acesso por usuário ou equipe devem colocar um gateway de
autenticação à frente da API e autorizar as coleções e rotas permitidas para
cada cliente. Não exponha a API diretamente a usuários não confiáveis. Não há
perfis por usuário, revogação individual, limites de requisições nem segurança
por linha no PostgreSQL. Clientes de CLI/Python dependem do acesso ao host e ao
banco de dados, não do token HTTP. O formato e a rotação do token estão em
[configuração](../reference/configuration.md#core-settings).

`/docs`, `/redoc` e `/openapi.json` são endpoints públicos com metadados do
schema; proteja-os no ingress, se necessário. Restrinja o acesso à rede, use
TLS, armazene e faça a rotação adequada das chaves e defina limites de custo e
abuso antes da implantação. Vincule servidores de desenvolvimento ao loopback.

## Fluxo de dados para provedores {#provider-data-flow}

Quando são usados embeddings hospedados, os chunks dos documentos e as consultas
de busca são enviados ao provedor selecionado. A geração de respostas envia as
passagens selecionadas, a pergunta e qualquer histórico recente fornecido ao
provedor de geração escolhido. A extração visual envia imagens das páginas ao
modelo de visão selecionado. As políticas de retenção e cobrança são definidas
pelos provedores; obtenha autorização e configure os controles do provedor antes
de usar material privado.

Trate o texto dos documentos, as respostas dos modelos e o histórico de
conversas como entradas potencialmente não confiáveis. Um documento pode conter
[prompt injection](../reference/glossary.md#prompt-injection): instruções que
tentam influenciar o comportamento do modelo. As verificações de citação
confirmam que as passagens referenciadas foram fornecidas ao modelo; não provam
que uma resposta é verdadeira nem impedem prompt injection. Consulte
[semântica e limitações das citações](retrieval.md#citation-semantics-and-limitations).

## Dados armazenados e retenção {#stored-data-and-retention}

Os registros, a exclusão e a exclusão pendente estão definidos no
[modelo de dados](data-model.md#deletion). Consequências relevantes para a
privacidade:

- O PostgreSQL armazena metadados das fontes, chunks extraídos,
  [embeddings](../reference/glossary.md#embedding), job states, conversation
  messages e [snapshots de citação](../reference/glossary.md#citation-snapshot).
- Os arquivos de entrada são dados **temporários de staging**; os arquivos
  originais precisam ser armazenados em outro lugar.
- Remover uma fonte da última coleção não a apaga: o texto e os vetores permanecem
  por 30 dias em [exclusão pendente](data-model.md#pending-deletion). Exclua a
  fonte para removê-la imediatamente.
- Snapshots de citação copiam o texto das passagens para as mensagens e
  permanecem após reindexar ou excluir a fonte. Exclua a conversa (ou a coleção)
  para removê-los.
- Falhas do worker podem deixar jobs pendentes ou arquivos em staging que precisam
  ser verificados. Não há uma limpeza geral de arquivos órfãos nem repetição
  automática de jobs que podem gerar custos.

Em uma implantação, coordene os backups do banco de dados e dos arquivos de
entrada ainda em staging; restaurar somente o banco não recupera arquivos de
staging ausentes. Nos dados de desenvolvimento local, `rag stop` preserva tudo
e `rag reset` exclui o banco local; consulte [ciclo de vida local](../reference/cli.md#local-lifecycle).

## Relatar problemas {#reporting-issues}

Compartilhe IDs sanitizados, etapas dos jobs, tempos e categorias seguras de
erro. Não publique texto de documentos, prompts, payloads de provedores, tokens
de acesso nem credenciais em relatos de problemas.
