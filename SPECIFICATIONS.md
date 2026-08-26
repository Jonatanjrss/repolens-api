
## Padrões comuns obrigatórios

- Python 3.13; `pyproject.toml`; ambiente e dependências gerenciados com `venv` (./.venv/bin/python).
- Código e documentação em inglês; README pode ter versão em português.
- Tipagem estática com `mypy` em modo estrito.
- Ruff para lint e formatação.
- Pytest, com testes unitários e de integração claramente separados.
- Cobertura mínima de 85%, sem usar a métrica como substituta da qualidade dos testes.
- Commits pequenos e semânticos; Conventional Commits.
- GitHub Actions executando lint, tipos, testes e build.
- Dependabot e análise de segurança do GitHub habilitados.
- `pre-commit`, `.editorconfig`, `LICENSE` MIT, `CONTRIBUTING.md`, `SECURITY.md` e changelog.
- README com problema, solução, arquitetura, instalação, exemplo real, decisões, limitações e próximos passos.
- Nenhum segredo, token ou dado pessoal versionado. Usar `.env.example` quando necessário.
- Logs estruturados; mensagens de erro úteis; validação nas fronteiras.
- Dependências externas encapsuladas por interfaces simples e substituíveis em testes.
- Evitar abstrações especulativas, microserviços desnecessários e recursos fora do escopo.

---

# RepoLens API

## Resumo

API REST que recebe relatórios JSON gerados pelo RepoLens Core, armazena execuções e permite consultar a evolução da qualidade de cada projeto.

## Objetivo profissional

Demonstrar contratos HTTP, validação, modelagem relacional, migrations, autenticação simples, tratamento de erros e testes de integração.

## Escopo funcional

- cadastrar projetos;
- criar token de ingestão por projeto, exibido uma única vez;
- receber um relatório versionado;
- rejeitar duplicata pelo par `project_id + commit_sha` de forma idempotente;
- listar execuções com paginação por cursor;
- consultar detalhes de uma execução;
- retornar série histórica de pontuação e resumo por regra;
- disponibilizar healthcheck e readiness check;
- expor OpenAPI automaticamente.

## Contratos principais

- `POST /v1/projects`
- `POST /v1/projects/{id}/tokens`
- `POST /v1/projects/{id}/runs`
- `GET /v1/projects/{id}/runs`
- `GET /v1/runs/{id}`
- `GET /v1/projects/{id}/trends`
- `DELETE /v1/projects/{id}`
- `GET /health`
- `GET /ready`

Definir exemplos de request/response, códigos HTTP e formato uniforme de erro antes da implementação.

## Requisitos técnicos

- FastAPI, SQLAlchemy 2 assíncrono, Alembic e PostgreSQL.
- SQLite poderá ser usado apenas em testes unitários que não dependam de comportamento específico do PostgreSQL; integração deve usar PostgreSQL real em container.
- UUIDs gerados pela aplicação; timestamps UTC.
- Camadas simples: API, aplicação, domínio e infraestrutura.
- Repositórios definidos por protocolo apenas quando facilitarem testes ou isolamento real.
- Tokens armazenados como hash, com prefixo identificável e comparação segura.
- Rate limiting básico para ingestão.
- Limites de tamanho do payload e validação do `schema_version`.
- Transação atômica na ingestão.
- Dockerfile multi-stage, usuário não-root e Compose para desenvolvimento.
- Configuração por ambiente usando Pydantic Settings.
- Logs JSON com request ID, sem registrar tokens nem payload completo.

## Modelo mínimo

- `Project`: id, name, slug, repository_url opcional, created_at;
- `IngestionToken`: id, project_id, token_hash, prefix, created_at, revoked_at;
- `ScanRun`: id, project_id, commit_sha, branch, score, schema_version, scanned_at, received_at;
- `RuleResult`: id, run_id, rule_id, status, points, evidence, guidance.

## Testes obrigatórios

- unidade para regras de aplicação;
- integração da API com PostgreSQL;
- migration do zero até o head;
- autenticação ausente, inválida e revogada;
- concorrência enviando duas vezes o mesmo commit;
- paginação estável;
- payload inválido, excessivo e com schema não suportado;
- contrato OpenAPI salvo e verificado contra mudanças intencionais.

## Critérios de aceite

- reenvio idêntico retorna o recurso existente sem duplicar dados;
- conflito com mesmo commit e conteúdo diferente retorna `409`;
- token em texto puro nunca aparece no banco ou nos logs;
- API inicia por Compose com um único comando documentado;
- migrations e testes rodam no CI;
- coleção de exemplos HTTP acompanha o repositório.

## Fora do escopo

- login social;
- equipes e permissões complexas;
- cobrança;
- WebSockets;
- editar relatórios recebidos.
