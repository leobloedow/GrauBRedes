import pandas as pd
import matplotlib.pyplot as plt
import sys

if len(sys.argv) > 1:
    filename = sys.argv[1]
else:
    filename = "log_v2.csv"

try:
    df = pd.read_csv(filename)
    if df.empty:
        print(f"Erro: O arquivo {filename} está vazio (apenas cabeçalho ou sem dados).")
        sys.exit(1)
except FileNotFoundError:
    print("arquivo não encontrado.")
    sys.exit(1)

df['Time_Relative'] = df['Timestamp'] - df['Timestamp'].iloc[0]

fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 12), sharex=True)
plt.subplots_adjust(hspace=0.3)

ax1.plot(df['Time_Relative'], df['RTT_us'] / 1000.0, color='tab:blue', label='RTT')
ax1.set_ylabel('RTT (ms)')
ax1.set_title('Evolução do RTT')
ax1.grid(True)
ax1.legend()

ax2.plot(df['Time_Relative'], df['Throughput_Bps'] / 1024.0, color='tab:green', label='Throughput')
ax2.set_ylabel('Throughput (KB/s)')
ax2.set_title('Evolução Throughput')
ax2.grid(True)
ax2.legend()

ax3.plot(df['Time_Relative'], df['CWND'], color='tab:red', label='CWND')
ax3.set_ylabel('CWND (Pacotes)')
ax3.set_xlabel('Tempo (segundos)')
ax3.set_title('Evolução CWND')
ax3.grid(True)
ax3.legend()

#imagem
output_image = filename.replace('.csv', '.png')
plt.savefig(output_image)
plt.show()