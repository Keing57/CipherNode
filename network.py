import os
import socket
import threading
from crypto import (
    generate_rsa_key_pair, serialize_public_key, deserialize_public_key,
    generate_aes_key, rsa_encrypt, rsa_decrypt, aes_encrypt, aes_decrypt
)

class P2PNode:
    def __init__(self, on_connected=None, on_disconnected=None, on_message=None, on_error=None, on_system_message=None, on_progress=None):
        self.server_socket = None
        self.connection = None
        self.address = None
        self.receive_thread = None
        self.running = False
        self.is_host = False
        
        # Callbacks
        self.on_connected = on_connected
        self.on_disconnected = on_disconnected
        self.on_message = on_message
        self.on_error = on_error
        self.on_system_message = on_system_message
        self.on_progress = on_progress
        
        # Crypto
        self.private_key, self.public_key = generate_rsa_key_pair()
        self.peer_public_key = None
        self.aes_key = None
        
        # File transfer state
        self.incoming_filename = None
        self.incoming_filesize = 0
        self.incoming_filepath = None
        self.incoming_bytes_received = 0

    def _handshake(self):
        # Sequential handshake to establish keys securely
        if self.is_host:
            # 1. Receive client's public key
            client_pk_bytes = self.connection.recv(1024)
            self.peer_public_key = deserialize_public_key(client_pk_bytes)
            # 2. Send our public key
            self.connection.sendall(serialize_public_key(self.public_key))
            # 3. Receive encrypted AES key (256 bytes for RSA-2048)
            encrypted_aes = self.connection.recv(1024)
            self.aes_key = rsa_decrypt(self.private_key, encrypted_aes)
            print("Handshake complete (Host). AES key established.")
        else:
            # 1. Send our public key
            self.connection.sendall(serialize_public_key(self.public_key))
            # 2. Receive host's public key
            host_pk_bytes = self.connection.recv(1024)
            self.peer_public_key = deserialize_public_key(host_pk_bytes)
            # 3. Generate AES key, encrypt with host's PK, send
            self.aes_key = generate_aes_key()
            encrypted_aes = rsa_encrypt(self.peer_public_key, self.aes_key)
            self.connection.sendall(encrypted_aes)
            print("Handshake complete (Client). AES key established.")

    def start_hosting(self, host, port):
        self.is_host = True
        def host_thread():
            try:
                self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.server_socket.bind((host, port))
                self.server_socket.listen(1)
                
                self.connection, self.address = self.server_socket.accept()
                
                self._handshake()
                self.start_receiving()
                
                if self.on_connected:
                    self.on_connected()
            except Exception as e:
                if self.on_error:
                    self.on_error(str(e))
                print(f"Hosting error: {e}")

        threading.Thread(target=host_thread, daemon=True).start()

    def connect_to_host(self, host, port):
        self.is_host = False
        def connect_thread():
            try:
                self.connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.connection.connect((host, port))
                self.address = (host, port)
                
                self._handshake()
                self.start_receiving()
                
                if self.on_connected:
                    self.on_connected()
            except Exception as e:
                if self.on_error:
                    self.on_error(str(e))
                print(f"Connection error: {e}")

        threading.Thread(target=connect_thread, daemon=True).start()

    def start_receiving(self):
        self.running = True
        def receive_loop():
            while self.running:
                try:
                    data = self.connection.recv(8192)
                    if not data:
                        break
                    
                    if self.on_message and self.aes_key:
                        try:
                            parts = data.split(b'|', 1)
                            if len(parts) == 2:
                                header_bytes, payload = parts
                                header = header_bytes.decode('utf-8')
                                
                                if header == 'MSG':
                                    plaintext = aes_decrypt(self.aes_key, payload)
                                    self.on_message(plaintext.decode('utf-8'))
                                elif header == 'FILEMETA':
                                    plaintext = aes_decrypt(self.aes_key, payload)
                                    meta_info = plaintext.decode('utf-8')
                                    meta_parts = meta_info.split('|', 1)
                                    if len(meta_parts) == 2:
                                        self.incoming_filename, filesize_str = meta_parts
                                        self.incoming_filesize = int(filesize_str)
                                        self.incoming_bytes_received = 0
                                        
                                        if self.on_system_message:
                                            self.on_system_message(f"Incoming file transfer request: {self.incoming_filename} ({self.incoming_filesize} bytes)")
                                        
                                        os.makedirs('downloads', exist_ok=True)
                                        self.incoming_filepath = os.path.join('downloads', self.incoming_filename)
                                        with open(self.incoming_filepath, 'wb') as f:
                                            pass
                                elif header == 'FILEDATA':
                                    plaintext = aes_decrypt(self.aes_key, payload)
                                    if self.incoming_filepath:
                                        with open(self.incoming_filepath, 'ab') as f:
                                            f.write(plaintext)
                                        
                                        self.incoming_bytes_received += len(plaintext)
                                        
                                        # Update progress callback
                                        if self.on_progress:
                                            self.on_progress(self.incoming_bytes_received, self.incoming_filesize)
                                        
                                        # Check if fully received
                                        if self.incoming_bytes_received >= self.incoming_filesize:
                                            if self.on_system_message:
                                                self.on_system_message(f"File transfer complete: {self.incoming_filename} successfully saved to downloads folder.", color="green")
                                            # Reset states
                                            self.incoming_filepath = None
                                            self.incoming_filename = None
                                            self.incoming_filesize = 0
                                            self.incoming_bytes_received = 0
                                elif header == 'FILEEOF':
                                    aes_decrypt(self.aes_key, payload) # Consume signal
                                else:
                                    print(f"Unknown packet header: {header}")
                            else:
                                print("Invalid packet format received (missing '|' separator).")
                        except Exception as crypto_err:
                            warning_msg = "SECURITY WARNING: Decryption failed! Message dropped (possible tampering or corruption)."
                            if self.on_system_message:
                                self.on_system_message(warning_msg, color="red")
                            print(f"Packet processing error: {crypto_err}")
                except ConnectionResetError:
                    print("Connection reset by peer.")
                    break
                except Exception as e:
                    print(f"Receive error: {e}")
                    break
            
            self.running = False
            self.close_connection()
            if self.on_disconnected:
                self.on_disconnected()

        self.receive_thread = threading.Thread(target=receive_loop, daemon=True)
        self.receive_thread.start()

    def send_message(self, message):
        if self.connection and self.running and self.aes_key:
            try:
                ciphertext = aes_encrypt(self.aes_key, message.encode('utf-8'))
                packet = b'MSG|' + ciphertext
                self.connection.sendall(packet)
                return True
            except ConnectionResetError:
                print("Send error: Connection reset by peer.")
                self.running = False
                self.close_connection()
            except Exception as e:
                print(f"Send error: {e}")
                self.running = False
                self.close_connection()
        return False

    def send_file_meta(self, filename, filesize):
        if self.connection and self.running and self.aes_key:
            try:
                meta_str = f"{filename}|{filesize}"
                ciphertext = aes_encrypt(self.aes_key, meta_str.encode('utf-8'))
                packet = b'FILEMETA|' + ciphertext
                self.connection.sendall(packet)
                return True
            except Exception as e:
                print(f"Send error: {e}")
                self.running = False
                self.close_connection()
        return False

    def send_file(self, filepath, filename, filesize):
        if not self.connection or not self.running or not self.aes_key:
            return False

        def file_send_thread():
            if not self.send_file_meta(filename, filesize):
                return
            
            try:
                sent_bytes = 0
                with open(filepath, 'rb') as f:
                    while True:
                        chunk = f.read(4096)
                        if not chunk:
                            eof_cipher = aes_encrypt(self.aes_key, b'EOF')
                            packet = b'FILEEOF|' + eof_cipher
                            self.connection.sendall(packet)
                            break
                        
                        ciphertext = aes_encrypt(self.aes_key, chunk)
                        packet = b'FILEDATA|' + ciphertext
                        self.connection.sendall(packet)
                        
                        sent_bytes += len(chunk)
                        if self.on_progress:
                            self.on_progress(sent_bytes, filesize)
            except Exception as e:
                print(f"File reading error: {e}")

        # Starts a dedicated background thread so it doesn't block the GUI
        threading.Thread(target=file_send_thread, daemon=True).start()
        return True

    def close_connection(self):
        if self.connection:
            try:
                self.connection.close()
            except:
                pass
            self.connection = None
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
            self.server_socket = None
        self.running = False
        self.incoming_filename = None
        self.incoming_filesize = 0
        self.incoming_filepath = None
        self.incoming_bytes_received = 0
        self.peer_public_key = None
        self.aes_key = None
