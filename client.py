import socket
import threading
import time
import sys

# basic settings
HOST = "127.0.0.1"
PORT = 5555
MAX_SIZE =10
WINDOW_SIZE = 4
TIMEOUT = 5
DYNAMIC_ENABLED = True

base_index = 0     
next_to_send = 0   
chunks = []        
last_ack_time = 0  

def load_config(path_file):
    config = {}
    try:
        with open(path_file, 'r') as f:#כל זמן שהתקפייה פתוחה תריץ את הקוד.
            for line in f:#
                if ":" in line:#מחפשת את הסימון ":" ומחלצת את המידע שאחריו
                    key, value = line.split(":", 1)# את המידע שלפני ואחרי הסימן מכניסה לזוג של מפתח-ערך 
                    key = key.strip().lower()# משנה את כל האותיות לאותיות קטנות
                    value = value.strip()#כנל גם לערך שאחרי הסמן"":"
                    if key in ['maximum_msg_size', 'window_size', 'timeout']:
                        config[key] = int(value)# מוסיפה את הטופל הזה לקונפיג
                    elif key == 'dynamic message size':
                        config[key] = value.lower() == 'true'# מוסיפה את הטופל הזה לקונפיג
                    else: config[key] = value 
        return config
    except Exception as e:
        print(f"Error reading config: {e}"); return None

# initial config
config = load_config(r"C:\Users\BobmoKlat\.vscode\PyServer\msg.txt") 
if config:
    TIMEOUT = config.get('timeout', 5)
    with open(config.get('message', ""), 'r', encoding='utf-8') as f:
         full_message = f.read()

def receive_thread(sct):
    global base_index, last_ack_time, MAX_SIZE
    while True:
        try:
            data = sct.recv(1024).decode()#תקבל את כל ההודעות לתוך דאטה
            if "ACK" in data:
                if "|" in data:#תחלק את הדאטה ללפני ואחרי "|"
                    ack_part, size_part = data.split("|")
                    ack_num = int(''.join(filter(str.isdigit, ack_part)))#חלץ את המספר אק שנמצא בתוך ack part
                    MAX_SIZE = int(size_part)# עדכן את המספר הזה להיות המשתנה הגלובלי MAX SIZE
                else:
                    ack_num = int(''.join(filter(str.isdigit, data)))
                
                print(f"[RECV] {data}") #תדפיס את האק וההודעה שהגיעה
                if ack_num >= base_index:#אם החבילה שהגיעה גדולה יותר או שווה לבסיס החלון 
                    base_index = ack_num + 1# תקדם את החלון
                    last_ack_time = time.time()#תעדכן את  הפרשי הזמנים של האק האחרון
                    #זה עבור חישוב טיימאווט
                    # Window slides forward
        except: break

sct = socket.socket(socket.AF_INET, socket.SOCK_STREAM)#פותחים סוקט חדש בשביל לחיצת ידיים.
try:#מתחילים נסיון של לחיצת ידיים
    sct.connect((HOST, PORT))#  מכוונים את הצינור למה להקשיב ולאן לנתב
    sct.sendall("SIN".encode())# מתחילים בלחיצה
    resp = sct.recv(1024).decode()# ממתינים לתשובה
    if resp == "SIN/ACK":
        sct.sendall("ACK".encode())
        print("Handshake: Established.")
        
        sct.sendall("GET_WINDOW_SIZE".encode())#שולחים בקשה לקבלת גודל חלון
        WINDOW_SIZE = int(sct.recv(1024).decode())# מיישמים את מה שקיבלנו
        sct.sendall("GET_MAX_SIZE".encode())#שולחים בקשה לגודל בתים מקסימלי
        raw_max = sct.recv(1024).decode()
        if "|" in raw_max:
            MAX_SIZE, dyn_flag = raw_max.split("|")# מפצלים את התשובה ל לפני ואחרי ה "|"
            MAX_SIZE = int(MAX_SIZE) # מעדכנים לפי מה שקיבלנו
            DYNAMIC_ENABLED = dyn_flag == "true" #מעדכנים אם  להשתמש בחלון דינמי
        print(f"Initial Config: Window={WINDOW_SIZE}, MaxSize={MAX_SIZE}")# תדפיס את הנתונים שקיבלת מהשרת

except Exception as e:#אם קרתה שגיאה אז צא מהפונקציה וסגור חיבור
    print(f"Connection failed: {e}"); sys.exit()

#קישור תהליכון לפונקציה המקבלת
threading.Thread(target=receive_thread, args=(sct,), daemon=True).start()

#  Main Sending Loop
while True:
    choose = input("\nPress 1 to send the txt file, 2 to type, or 'exit' to quit: ")
    if choose.lower() == 'exit': break
    if choose == "2":
        full_message = input("Type your text: ")

    # IMPORTANT: Signal server to reset for a new message
    sct.sendall("START_DATA".encode())#הודעה מיועדת לשרת כדי לומר לוו שאני  שולח הודעה 
    print("[SEND] Sent START_DATA signal.")

    chunks = []
    for i in range(0, len(full_message), MAX_SIZE):
        segment = full_message[i : i + MAX_SIZE]
        chunks.append(f"M{len(chunks)}:{segment}")
        #מוסיף לתוך המערך את חלק ההודעה שחתכנו
    
    base_index = 0
    next_to_send = 0
    last_ack_time = time.time()

    # sliding window logic 
    while base_index < len(chunks):
        #אם אנחנו עדיין במסגרת החלון וגם אנחנו לא בחבילה האחרונה
        if next_to_send < base_index + WINDOW_SIZE and next_to_send < len(chunks):
            print(f"[SEND] Sending: M{next_to_send}")
            sct.sendall(chunks[next_to_send].encode())#תשלח את החבילה הבאה בתור
            next_to_send += 1#תקדם את המיועדת לשליחה הבאה 
            last_ack_time = time.time()#עדכן את הזמן

        # Timeout management 
        if time.time() - last_ack_time > TIMEOUT:#אם חרגת מהזמן 
            print("[TIMEOUT] Retransmitting current window...")
            last_ack_time = time.time()#אפס את הדילאיי
            for i in range(base_index, next_to_send):#שלח את כל החבילות שוב
                sct.sendall(chunks[i].encode())
        
        time.sleep(0.05)

    sct.sendall("END_DATA".encode())
    print("--- Message Transfer Complete ---")