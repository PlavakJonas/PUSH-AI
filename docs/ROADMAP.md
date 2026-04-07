# PUSH AI Roadmap

## Implantado

### Core e integracao

1. Persistencia em SQLite como opcao extra alem do JSON.
2. Adaptador websocket para consumo de resultados em tempo real sem polling.
3. Sistema de plugins para terceiros publicarem estrategias sem alterar o core.
4. Suporte a roleta europeia e americana como variantes selecionaveis.
5. Exportacao de metricas em Prometheus, JSON e CSV.

### Analise, simulacao e laboratorio

1. Modulo de benchmarking de latencia por estrategia.
2. Dashboard local com hit rate, cobertura, distribuicao, streaks, calibracao, latencia e promotion score.
3. Simulador de estrategias com replay historico e comparacao contra baseline aleatorio.
4. Recorder de datasets em JSONL com separacao treino/validacao.
5. Calibrador historico com validacao `replay`, `holdout`, `walk_forward` e modo `auto`.
6. Modo laboratorio para testar thresholds, janelas, cobertura e pesos sem mexer no core.

### Camadas adaptativas e guardrails

1. Meta-estrategia inicial para ativar subconjuntos de estrategias por mesa em modo adaptativo.
2. Motor hibrido com heuristicas ultra-rapidas e scorer leve opcional.
3. Politicas configuraveis de bankroll e risco para o sistema hospedeiro.
4. Limite de confianca maxima para reduzir overclaim.
5. Avisos claros de risco e aleatoriedade na documentacao e na superficie da API.
6. Logs de decisao por estrategia para auditoria.
7. Suite de testes de regressao para proteger pesos default e fluxos principais.

## Implantado em versao inicial

1. Camada de calibracao para aproximar score interno e confianca observada.
Observacao: a base atual mede erro de calibracao, aplica promotion score e expoe sinais para ajuste. Ainda cabe evoluir para tecnicas mais fortes de recalibracao probabilistica, se quisermos ir alem da versao atual.

2. Recorder de dataset para historico bruto e rotulagem operacional.
Observacao: o motor ja registra entradas utilizaveis para treino e validacao. Ainda podemos enriquecer os campos conforme o sistema hospedeiro exigir.

## Proximos refinamentos que ainda valem muito a pena

1. Recalibracao probabilistica mais avancada para confianca final, como isotonic ou Platt-like, quando houver dataset suficiente.
2. Benchmark automatico continuo com alarmes quando a latencia por estrategia sair da janela-alvo.
3. Painel local com comparativos historicos entre pesos promovidos, revisados e descartados.
4. Politicas de risco mais detalhadas no dashboard para configuracao manual sem depender da API.
5. Conectores adicionais para ingestao em tempo real alem de websocket puro.
6. Plugin SDK com templates oficiais e validacao de contratos para contribuidores externos.

## Direcao tecnica

O foco do PUSH AI continua sendo:

1. Resposta extremamente rapida entre giros.
2. Integracao simples ao sistema hospedeiro.
3. Ajuste empirico com validacao separada para reduzir autoengano.
4. Base open source segura para extensao por terceiros.
