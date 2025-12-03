import socket
import select
import struct
import time
import sys
import csv

LOCAL_HOST = '0.0.0.0'
LOCAL_PORT = 9090
LOG_FILE = 'log_v2.csv' 

def get_tcp_info(sock):
    """ Extrai RTT, CWND e Retransmissões do kernel. """
    try:
        # TCP_INFO = 11
        raw_info = sock.getsockopt(socket.SOL_TCP, 11, 104) 
        
        fmt = "6B 2x I I I I I I I I I I I I I I I I I I I"

        unpacked = struct.unpack(fmt, raw_info[:struct.calcsize(fmt)])
        
        tcpi_retrans = unpacked[2]
        tcpi_rtt = unpacked[21]
        tcpi_snd_cwnd = unpacked[24]
        
        return tcpi_rtt, tcpi_snd_cwnd, tcpi_retrans
    except Exception as e:

        # print(f"Erro TCP_INFO: {e}") 
        return 0, 0, 0

def apply_buffer_tuning(sock, rtt_us):
    """
    POLÍTICA 1: Ajuste Dinâmico de Buffer
    Cenário: Alta Latência.
    """
    rtt_ms = rtt_us / 1000.0
    
    if rtt_ms > 100:
        new_size = 256 * 1024 
        policy = "HIGH_LAT"
    elif rtt_ms > 10:
        new_size = 64 * 1024
        policy = "NORMAL"
    else:
        new_size = 16 * 1024
        policy = "LOW_LAT"

    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, new_size)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, new_size)
        return policy, new_size
    except Exception:
        return "ERROR", 0

def apply_tcp_pacing(retransmits, last_retransmits):
    """
    POLÍTICA 2: TCP Pacing (Controle de Taxa) 
    Cenário: Perda de Pacotes.
    Se detectar novas retransmissões, dorme 5ms para aliviar a rede.
    """
    if retransmits > last_retransmits:
        time.sleep(0.005) # 5ms
        return True
    return False

def main():
    if len(sys.argv) != 3:
        print("Uso: python proxy_optimized.py <IP_SERVIDOR> <PORTA_SERVIDOR>")
        sys.exit(1)

    REMOTE_HOST = sys.argv[1]
    REMOTE_PORT = int(sys.argv[2])

    # Log
    with open(LOG_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Timestamp', 'RTT_us', 'CWND', 'Retransmits', 'Throughput_Bps', 'Buffer_Policy', 'Pacing_Active'])

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((LOCAL_HOST, LOCAL_PORT))
    server_socket.listen(1)
    
    print(f"[*] Proxy OTIMIZADO (Buffer+Pacing) ouvindo em {LOCAL_PORT} -> {REMOTE_HOST}:{REMOTE_PORT}")
    
    client_socket, addr = server_socket.accept()
    print(f"[*] Cliente conectado: {addr}")

    remote_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    remote_socket.connect((REMOTE_HOST, REMOTE_PORT))

    sockets = [client_socket, remote_socket]

    last_time = time.time()
    bytes_in_interval = 0
    
    # Controle para o Pacing
    last_retrans_count = 0
    pacing_active = False

    try:
        while True:
            readable, _, _ = select.select(sockets, [], [], 0.1)

            # metricas
            rtt, cwnd, ret = get_tcp_info(remote_socket)
            
            #Buffer
            buf_policy, buf_size = apply_buffer_tuning(remote_socket, rtt)
            
            # TCP Pacing
            if apply_tcp_pacing(ret, last_retrans_count):
                pacing_active = True
            
            last_retrans_count = ret

            # Log e Throughput
            current_time = time.time()
            time_diff = current_time - last_time
            
            if time_diff >= 0.5:
                throughput = bytes_in_interval / time_diff
                
                with open(LOG_FILE, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow([current_time, rtt, cwnd, ret, throughput, buf_policy, pacing_active])
                
                status_pacing = "[PACING]" if pacing_active else ""
                print(f"\rRTT:{rtt}us | CWND:{cwnd} | Ret:{ret} | Opt:{buf_policy} {status_pacing} | Vel:{throughput/1024:.2f}KB/s", end="")
                
                last_time = current_time
                bytes_in_interval = 0
                pacing_active = False 

            if not readable:
                continue

            for s in readable:
                data = s.recv(4096)
                if not data:
                    print("\n[*] Conexão fechada.")
                    return

                bytes_in_interval += len(data)

                if s is client_socket:
                    remote_socket.sendall(data)
                else:
                    client_socket.sendall(data)

    except KeyboardInterrupt:
        print("\nParando...")
    finally:
        client_socket.close()
        remote_socket.close()
        server_socket.close()

if __name__ == '__main__':
    main()