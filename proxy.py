import socket
import select
import struct
import time
import sys
import csv

LOCAL_HOST = '0.0.0.0'
LOCAL_PORT = 9090
LOG_FILE = 'log.csv'

def get_tcp_info(sock):
    """ Extrai RTT, CWND e Retransmissões do kernel. """
    try:
        # TCP_INFO constante é 11
        raw_info = sock.getsockopt(socket.SOL_TCP, 11, 104) 
        
        fmt = "6B 2x I I I I I I I I I I I I I I I I I I I"
        
        unpacked = struct.unpack(fmt, raw_info[:struct.calcsize(fmt)])

        tcpi_retrans = unpacked[2]
        tcpi_rtt = unpacked[21]
        tcpi_snd_cwnd = unpacked[24]
        
        return tcpi_rtt, tcpi_snd_cwnd, tcpi_retrans
    except Exception as e:
        #debug
        # print(f"Erro TCP_INFO: {e}") 
        return 0, 0, 0

def main():
    if len(sys.argv) != 3:
        print("python proxy.py <ip servidor> <porta>")
        sys.exit(1)

    REMOTE_HOST = sys.argv[1]
    REMOTE_PORT = int(sys.argv[2])

    # log
    with open(LOG_FILE, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Timestamp', 'RTT_us', 'CWND', 'Retransmits', 'Throughput_Bps'])

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((LOCAL_HOST, LOCAL_PORT))
    server_socket.listen(1)
    
    print(f"[*] Proxy ouvindo em {LOCAL_PORT} -> {REMOTE_HOST}:{REMOTE_PORT}")
    
    client_socket, addr = server_socket.accept()
    print(f"[*] Cliente conectado: {addr}")

    remote_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    remote_socket.connect((REMOTE_HOST, REMOTE_PORT))

    sockets = [client_socket, remote_socket]

    last_time = time.time()
    bytes_in_interval = 0

    try:
        while True:
            readable, _, _ = select.select(sockets, [], [], 0.1)

            # metricas
            rtt, cwnd, ret = get_tcp_info(remote_socket)
            
            # throughput
            current_time = time.time()
            time_diff = current_time - last_time
            
            # log
            if time_diff >= 0.5:
                throughput = bytes_in_interval / time_diff
                
                # csv
                with open(LOG_FILE, 'a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow([current_time, rtt, cwnd, ret, throughput])
                
                print(f"\rRTT: {rtt}us | CWND: {cwnd} | Retrans: {ret} | Vel: {throughput/1024:.2f} KB/s", end="")
                
                #Reset counters
                last_time = current_time
                bytes_in_interval = 0

            if not readable:
                continue

            for s in readable:
                data = s.recv(4096)
                if not data:
                    print("\n[*] Conexão fechada.")
                    return

                # contagem de bytes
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