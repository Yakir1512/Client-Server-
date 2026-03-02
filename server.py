import socket
import threading

# globals
MAX_SIZE = 32
WINDOW_SIZE = 8
HOST = '127.0.0.1'
PORT = 5555
DYNAMIC_MODE =True 

class ClientHandler(threading.Thread):
    def __init__(self, client_socket, address):
        threading.Thread.__init__(self)
        self.socket = client_socket
        self.address = address
        self.expected_seq = 0 
        self.buffer = {}

    def run(self):
        try:
            # 1. triple handshake
            data = self.socket.recv(1024).decode()
            if data == "SIN":
                self.socket.sendall("SIN/ACK".encode()) 
                ack = self.socket.recv(1024).decode() 
                if ack != "ACK": return
                print(f"[{self.address}] Handshake Complete.")

            while True:
                # settings reset before new message
                self.expected_seq = 0
                self.buffer = {}
                
                # 2. waiting for settings request or START_DATA
                print(f"[{self.address}] Ready for a new message. Waiting for START_DATA...")
                ready_to_receive = False
                while not ready_to_receive:
                    req = self.socket.recv(1024).decode()
                    if not req: return # connection closed by client
                    
                    if "GET_MAX_SIZE" in req:
                        resp = f"{MAX_SIZE}|{str(DYNAMIC_MODE).lower()}"
                        self.socket.sendall(resp.encode())
                    elif "GET_WINDOW_SIZE" in req:
                        self.socket.sendall(str(WINDOW_SIZE).encode())
                    elif "START_DATA" in req:
                        print(f"[{self.address}] Received START_DATA signal.")
                        ready_to_receive = True 
                
                # 3. loop for data segments
                while True:
                    data = self.socket.recv(1024).decode()
                    if not data or "END_DATA" in data: 
                        print(f"[{self.address}] Received END_DATA signal.")
                        break 

                    if data.startswith("M"):
                        header, payload = data.split(":", 1)
                        seq_num = int(header[1:]) 
                        print(f"[{self.address}] RECV: {header}") # Log incoming segment

                        # Cumulative ACK logic
                        if seq_num == self.expected_seq:
                            self.expected_seq += 1
                            while self.expected_seq in self.buffer:
                                del self.buffer[self.expected_seq]
                                self.expected_seq += 1
                        elif seq_num > self.expected_seq:
                            self.buffer[seq_num] = payload
                            print(f"[{self.address}] Out of order: {header} stored in buffer.")

                        # send updated ACK 
                        current_ack = self.expected_seq - 1
                        ack_msg = f"ACK{current_ack}|{MAX_SIZE}" if DYNAMIC_MODE else f"ACK{current_ack}"
                        self.socket.sendall(ack_msg.encode())
                        print(f"[{self.address}] SENT: {ack_msg}") # Log outgoing ACK
                
                print(f"[{self.address}] Transfer finished. Returning to command phase.")

        except Exception as e:
            print(f"Error with {self.address}: {e}")
        finally:
            print(f"[{self.address}] Closing connection.")
            self.socket.close()

# server initiation
server_sct = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_sct.bind((HOST, PORT))
server_sct.listen(5)
print(f"Server listening on {HOST}:{PORT}")

while True:
    client_sock, addr = server_sct.accept()
    print(f"Accepted new connection from {addr}")
    ClientHandler(client_sock, addr).start()