# PUSH AI

PUSH AI e um motor local e open source para analise estatistica de roleta com foco em baixa latencia, integracao simples e evolucao colaborativa.

Ele pode atuar como:

1. Motor principal de analise para um sistema de roleta.
2. Extensao de apoio para score, confianca, calibracao e metricas.

Importante: roleta continua sendo um jogo aleatorio com vantagem da casa. O PUSH AI foi desenhado para gerar sinais e apoio estatistico com boa janela operacional, nao para prometer lucro garantido.

## O que ja vem nesta base

1. Engine stateful com aprendizado online leve.
2. Persistencia por perfil de mesa em JSON ou SQLite.
3. Dashboard local tecnico para ajuste, auditoria e observabilidade.
4. API local com FastAPI e adaptador websocket.
5. Benchmark de latencia por estrategia.
6. Simulador com replay historico e baseline aleatorio.
7. Calibrador com `replay`, `holdout`, `walk_forward` e selecao `auto`.
8. Promotion score para promover pesos com mais criterio.
9. Recorder de datasets em JSONL com split treino/validacao.
10. Exportacao de metricas em Prometheus, JSON e CSV.
11. Sistema de plugins para estrategias externas.
12. Suporte a roleta europeia e americana.
13. Rede neural leve e online por estrategia, persistida por perfil de mesa.
14. Meta-selecao adaptativa de estrategias por mesa.
15. Modo laboratorio para testar thresholds, cobertura e pesos.
16. Guardrails como cap de confianca, logs de decisao e avisos de risco.

## Instalacao

```bash
pip install -e .[api,dev]
```

## Uso rapido como biblioteca

```python
from push_ai import RouletteEngine

engine = RouletteEngine(
    name="PUSH AI",
    table_id="mesa-principal",
    variant="european",
)

engine.seed([32, 15, 19, 4, 21, 2, 25, 17, 34, 6])
report = engine.analyze_current(minimum_confidence=0.55)

for item in report.recommendations:
    print(item.strategy, item.label, item.confidence, item.neural_score)
```

## CLI

Exemplos principais:

```bash
push-ai analyze --numbers "32,15,19,4,21,2,25,17,34,6" --json
push-ai backtest --numbers "32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8" --json
push-ai calibrate --numbers "32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24" --burn-in 8 --epochs 2 --json
push-ai benchmark --numbers "32,15,19,4,21,2,25,17,34,6,27,13" --repeats 10 --json
push-ai simulate --numbers "32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24" --burn-in 8 --json
push-ai lab-run --numbers "32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8" --json
push-ai serve --host 127.0.0.1 --port 8765
```

Rodando direto do repositorio:

```bash
python run_push_ai.py analyze --numbers "32,15,19,4,21,2,25,17,34,6" --json
```

Servidor com SQLite:

```bash
push-ai serve --store-backend sqlite --store-path .push_ai/profiles.db --table-id mesa-principal
```

Roleta americana com `00`:

```bash
push-ai analyze --variant american --numbers "0,28,9,26,30,11,7,20,32,17,5,22,34,15,3,24,36,13,1,00" --json
```

Plugin externo:

```bash
push-ai serve --plugin-dir .\\plugins --plugin-dir C:\\estrategias\\push-ai
```

Exportacao de metricas:

```bash
push-ai export-metrics --table-id mesa-principal --format prometheus
push-ai export-metrics --table-id mesa-principal --format json
push-ai export-metrics --table-id mesa-principal --format csv
```

Split de dataset:

```bash
push-ai split-dataset --input .push_ai\\datasets\\mesa-principal.jsonl --train-out train.jsonl --validation-out validation.jsonl --train-ratio 0.8
```

## API local

Suba o servidor:

```bash
push-ai serve
```

Rotas principais:

1. `GET /health`
2. `GET /dashboard`
3. `GET /metrics`
4. `GET /v1/dashboard/metrics`
5. `GET /v1/metrics/export?format=json|csv|prometheus`
6. `GET /v1/profiles`
7. `POST /v1/profiles/load`
8. `POST /v1/profiles/save`
9. `GET /v1/config`
10. `POST /v1/config`
11. `POST /v1/calibration/run`
12. `POST /v1/benchmark/run`
13. `POST /v1/simulator/run`
14. `POST /v1/laboratory/run`
15. `POST /v1/dataset/split`
16. `POST /v1/analyze`
17. `POST /v1/session/seed`
18. `POST /v1/session/spin`
19. `GET /v1/session/state`
20. `POST /v1/session/reset`
21. `WS /ws/live`

Exemplo de payload para analise:

```json
{
  "numbers": [32, 15, 19, 4, 21, 2, 25, 17, 34, 6],
  "minimum_confidence": 0.55,
  "variant": "european"
}
```

Exemplo websocket:

```json
{"action":"seed","numbers":[32,15,19,4,21,2,25,17,34,6]}
{"action":"spin","number":27,"minimum_confidence":0.55}
```

## Perfis persistentes por mesa

Cada perfil pode persistir:

1. Historico recente.
2. Pesos adaptativos por estrategia.
3. Metricas de hit rate e cobertura.
4. Buckets de calibracao.
5. Latencia media, maxima e P95.
6. Historico de promotion score.
7. Logs de decisao e configuracao operacional.
8. Estado do recorder de dataset.

JSON fica em `.push_ai/tables/<table_id>.json`.

SQLite fica no arquivo `.db` definido por `--store-path`.

## Dashboard local

O dashboard e auxiliar. Ele nao substitui o sistema hospedeiro que vai incorporar o PUSH AI.

Hoje ele serve para:

1. Carregar e salvar perfis.
2. Ajustar configuracoes como `learning_rate`, `variant`, modo adaptativo, cap de confianca e recorder.
3. Ver hit rate, cobertura e latencia por estrategia.
4. Acompanhar calibracao por buckets.
5. Ver graficos de distribuicao e streaks.
6. Acompanhar o `promotion.score` com semaforo visual.
7. Revisar historico de promocoes do perfil.

## Calibracao e promocao de pesos

O calibrador roda replay historico e mede:

1. Edge por estrategia contra a cobertura natural.
2. Erro de calibracao entre confianca e acerto observado.
3. Desempenho da estrategia top-1.
4. Baseline contra validacao fora da amostra.
5. Promotion score final para `promote`, `review` ou `hold`.

Modos de validacao:

1. `auto`
2. `replay`
3. `holdout`
4. `walk_forward`

Exemplo com `auto`:

```bash
push-ai calibrate \
  --table-id mesa-principal \
  --store-backend sqlite \
  --store-path .push_ai/profiles.db \
  --numbers "32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24,16,33,1,20,14,31,9,22,18,29" \
  --burn-in 8 \
  --epochs 2 \
  --validation-mode auto \
  --apply \
  --json
```

## Recorder, simulacao e laboratorio

O recorder salva dataset operacional para treino e validacao futura.

O simulador compara estrategias do motor contra uma baseline aleatoria com a mesma cobertura.

O laboratorio permite experimentar:

1. thresholds de confianca
2. caps de confianca
3. modos de estrategia
4. variacoes leves sem mexer no core

## Plugins

Plugins podem publicar estrategias externas sem alterar os arquivos centrais do PUSH AI.

Um plugin Python pode expor:

1. `register()`
2. `STRATEGIES`

Cada estrategia externa entra no ciclo normal de score, simulacao, benchmark e dashboard.

## Guardrails

O projeto inclui:

1. Cap de confianca maxima.
2. Avisos claros sobre risco e aleatoriedade.
3. Logs de decisao por estrategia para auditoria.
4. Suite de regressao para proteger a base antes de mudar pesos default.

## Estrutura do repositorio

```text
src/push_ai/
  analytics.py
  api/
  backtest.py
  benchmark.py
  calibrator.py
  cli.py
  constants.py
  dataset.py
  engine.py
  exporters.py
  lab.py
  models.py
  plugins.py
  risk.py
  simulator.py
  strategies.py
tests/
examples/
docs/
```

## Roadmap

O status consolidado esta em [docs/ROADMAP.md](docs/ROADMAP.md).

## Contribuicoes

Veja [CONTRIBUTING.md](CONTRIBUTING.md).

## Contato e apoio

1. Desenvolvedor: Jonas
2. Email e chave PIX: `webmassacration@gmail.com`
