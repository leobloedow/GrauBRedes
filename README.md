# Documentação do Projeto: Proxy TCP com Otimizações de Rede

Este projeto implementa um Proxy TCP em Python capaz de interceptar tráfego entre um cliente e um servidor, monitorar métricas de rede (RTT, CWND, Retransmissões) e aplicar otimizações em tempo real para melhorar o desempenho em cenários de alta latência ou perda de pacotes.

## Como Rodar com Docker

Assumindo que você já possui o Docker instalado e deseja simular um ambiente com 3 containers: **Servidor**, **Proxy** e **Cliente**.

### 1. Iniciar o Servidor
No container do servidor, inicie o serviço (ex: container com imagem gcc com o servidor trabalhado em aula):
```bash
./servidor <porta>
```

### 2. Iniciar o Proxy
No container do proxy, inicie o script Python conectando-se ao IP e Porta do servidor.
**Opção A: Proxy Básico**
```bash
python proxy.py <IP_DO_SERVIDOR> <PORTA_DO_SERVIDOR>
```
**Opção B: Proxy Otimizado**
```bash
python proxy_otimizacoes.py <IP_DO_SERVIDOR> <PORTA_DO_SERVIDOR>
```
*O proxy ficará ouvindo na porta 9090.*

### 3. Iniciar o Cliente
No container do cliente, conecte-se ao **IP do container do Proxy** na porta 9090:
```bash
./cliente <IP_DO_PROXY> 9090
```

### 4. Uso e Encerramento
O cliente agora está se comunicando com o servidor através do proxy.
*   Para encerrar a conexão e parar os scripts, digite `exit` no terminal do cliente.

---

## Funcionamento dos Scripts

### 1. `proxy.py` (Proxy Básico)
Este é um proxy TCP simples.
*   **Interceptação**: Ele cria um socket servidor na porta 9090. Quando um cliente conecta, ele abre uma nova conexão com o servidor de destino.
*   **Encaminhamento**: Usa `select.select()` para monitorar os sockets. Tudo que chega do cliente é enviado ao servidor e vice-versa.
*   **Monitoramento**: Periodicamente (a cada 0.5s), ele consulta o kernel Linux (usando `getsockopt` com `TCP_INFO`) para ler métricas reais da conexão TCP, como RTT (latência), CWND (Janela de Congestionamento) e Retransmissões.
*   **Logging**: Salva essas métricas em um arquivo CSV (`log.csv`) para análise posterior.

### 2. `proxy_otimizacoes.py` (Proxy Otimizado)
Este script estende o proxy básico adicionando inteligência para reagir às condições da rede.
*   Além de encaminhar e monitorar, ele analisa as métricas em tempo real.
*   Com base no RTT e na perda de pacotes, ele aplica **Políticas de Otimização** (explicadas abaixo) para tentar melhorar o throughput ou reduzir a congestão.
*   Gera um log mais detalhado (`log_v2.csv`), incluindo qual política de buffer está ativa e se o Pacing foi acionado.

---

## Comparação: Básico vs Otimizado

| Característica | Proxy Básico (`proxy.py`) | Proxy Otimizado (`proxy_otimizacoes.py`) |
| :--- | :--- | :--- |
| **Objetivo** | Apenas monitorar e encaminhar pacotes. | Monitorar, encaminhar e **melhorar** a performance. |
| **Buffers** | Usa o tamanho padrão do SO (geralmente fixo ou auto-tuning padrão). | Ajusta o tamanho do buffer **dinamicamente** baseado no RTT. |
| **Perda de Pacotes** | Ignora (deixa o TCP padrão lidar). | Ativa **TCP Pacing** (pausas) para aliviar a rede. |
| **Uso Ideal** | Diagnóstico e coleta de dados (baseline). | Ambientes desafiadores (alta latência, satélite, Wi-Fi instável). |

---

## Políticas de Otimização Detalhadas

O script `proxy_otimizacoes.py` implementa duas técnicas principais para lidar com problemas de rede:

### 1. Ajuste Dinâmico de Buffer (Dynamic Buffer Tuning)
**Problema:** O protocolo TCP precisa de um buffer de envio/recebimento grande o suficiente para preencher o "tubo" da rede. Esse tamanho ideal é calculado pelo BDP (Bandwidth-Delay Product).
*   Se o buffer for **pequeno demais** em uma rede de alta latência (ex: link internacional), o throughput fica limitado, pois o sender para de enviar enquanto espera os ACKs.
*   Se o buffer for **grande demais** em uma rede rápida, desperdiça memória e pode causar *bufferbloat* (aumento de latência).

**Solução Implementada:**
O script verifica o **RTT (Round Trip Time)** a cada ciclo e ajusta o tamanho do buffer (`SO_SNDBUF` e `SO_RCVBUF`) do socket:
*   **Cenário de Alta Latência (RTT > 100ms):** Define o buffer para **256 KB**. Isso permite manter muitos dados em trânsito, essencial para conexões longas.
*   **Cenário Normal (10ms < RTT < 100ms):** Define o buffer para **64 KB**. Um valor equilibrado para internet banda larga típica.
*   **Cenário de Baixa Latência (RTT < 10ms):** Define o buffer para **16 KB**. Ideal para redes locais (LAN), economizando recursos e mantendo a agilidade.

### 2. TCP Pacing (Controle de Taxa na Aplicação)
**Problema:** Quando ocorre perda de pacotes (detectada pelo aumento no contador de retransmissões), significa que a rede está congestionada. Se o proxy continuar enviando dados na velocidade máxima, ele só vai piorar o congestionamento, causando mais perdas e forçando o TCP a reduzir drasticamente a velocidade (Multiplicative Decrease).

**Solução Implementada:**
O script monitora o contador de **Retransmissões** do kernel (`tcpi_retrans`).
*   Se ele detecta que o número de retransmissões aumentou em relação à última medição, ele entende que a rede está sofrendo.
*   **Ação:** Ele força uma pequena pausa (`time.sleep(0.005)` ou 5ms) no loop de envio.
*   **Efeito:** Isso reduz momentaneamente a taxa de envio de dados pela aplicação. Essa "respiração" dá tempo para a fila do roteador esvaziar e a rede se recuperar, evitando que o TCP entre em colapso total (timeout).

## Simulação dos cenários de teste:

### Cenário 1: Baseline (Sem adição de latência ou perda de pacotes)

Remover qualquer alteração feita pelo tc no container do servidor.

```tc qdisc del dev eth0 root```

### Cenário 2: 100ms de Latência

Adiciona 100ms de latência no container do servidor.

```tc qdisc add dev eth0 root netem delay 100ms```

### Cenário 3: Latência e perdas de pacotes

Mantém os 100ms de latência e introduz 2% de perdas de pacotes no container do servidor.

```tc qdisc add dev eth0 root netem delay 100ms loss 2%```

