import os
import queue
import tkinter as tk
from tkinter import scrolledtext, messagebox, filedialog, ttk
from datetime import datetime
from network import P2PNode

class ChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title("P2P Chat")
        self.root.geometry("650x500") 
        
        # Thread-safe queue for UI updates
        self.gui_queue = queue.Queue()
        
        # Initialize network node with callbacks pushing to queue
        self.node = P2PNode(
            on_connected=lambda: self.gui_queue.put(('connected', None)),
            on_disconnected=lambda: self.gui_queue.put(('disconnected', None)),
            on_message=lambda msg: self.gui_queue.put(('message', msg)),
            on_error=lambda err: self.gui_queue.put(('error', err)),
            on_system_message=lambda msg, color=None: self.gui_queue.put(('system', (msg, color))),
            on_progress=lambda current, total: self.gui_queue.put(('progress', (current, total)))
        )

        # Top Frame for Connection
        top_frame = tk.Frame(root)
        top_frame.pack(padx=10, pady=10, fill=tk.X)

        tk.Label(top_frame, text="IP:").pack(side=tk.LEFT)
        self.ip_entry = tk.Entry(top_frame, width=15)
        self.ip_entry.insert(0, "127.0.0.1")
        self.ip_entry.pack(side=tk.LEFT, padx=(0, 10))

        tk.Label(top_frame, text="Port:").pack(side=tk.LEFT)
        self.port_entry = tk.Entry(top_frame, width=8)
        self.port_entry.insert(0, "5000")
        self.port_entry.pack(side=tk.LEFT, padx=(0, 10))

        self.connect_btn = tk.Button(top_frame, text="Connect", command=self.start_connecting)
        self.connect_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.host_btn = tk.Button(top_frame, text="Host", command=self.start_hosting)
        self.host_btn.pack(side=tk.LEFT)

        # Secure Connection Status Label
        self.status_label = tk.Label(top_frame, text="Connection: Disconnected", fg="red", font=("Arial", 10, "bold"))
        self.status_label.pack(side=tk.RIGHT, padx=(10, 0))

        # Middle Frame for Chat
        chat_frame = tk.Frame(root)
        chat_frame.pack(padx=10, pady=(0, 5), fill=tk.BOTH, expand=True)

        self.chat_text = scrolledtext.ScrolledText(chat_frame, state=tk.DISABLED)
        self.chat_text.pack(fill=tk.BOTH, expand=True)

        # Progress Frame
        self.progress_frame = tk.Frame(root)
        self.progress_frame.pack(padx=10, pady=(0, 5), fill=tk.X)
        self.progress_bar = ttk.Progressbar(self.progress_frame, orient='horizontal', mode='determinate', length=100)
        self.progress_bar.pack(fill=tk.X)

        # Bottom Frame for Input
        bottom_frame = tk.Frame(root)
        bottom_frame.pack(padx=10, pady=(0, 10), fill=tk.X)

        self.msg_entry = tk.Entry(bottom_frame, state=tk.DISABLED)
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        # Ensure 'Enter' key sends the message
        self.msg_entry.bind("<Return>", lambda event: self.send_message())

        self.send_btn = tk.Button(bottom_frame, text="Send", width=10, command=self.send_message, state=tk.DISABLED)
        self.send_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        self.send_file_btn = tk.Button(bottom_frame, text="Send File", width=10, command=self.select_file, state=tk.DISABLED)
        self.send_file_btn.pack(side=tk.LEFT)
        
        # Start GUI queue processing loop
        self.root.after(100, self.process_queue)

    def process_queue(self):
        """Processes all messages in the thread-safe queue to update the GUI."""
        try:
            while True:
                msg_type, data = self.gui_queue.get_nowait()
                
                if msg_type == 'connected':
                    self.enable_chat_input()
                    self.update_status("Secure (AES-256) \U0001F512", "green")
                    self.log_message(f"[System] Securely connected to {self.node.address}")
                elif msg_type == 'disconnected':
                    self.reset_buttons()
                    self.update_status("Disconnected", "red")
                    self.log_message("[System] Connection Lost")
                elif msg_type == 'message':
                    self.log_message(f"[Peer] {data}")
                elif msg_type == 'error':
                    self.reset_buttons()
                    self.update_status("Disconnected", "red")
                    messagebox.showerror("Connection Error", data)
                    self.log_message(f"[System] Error: {data}")
                elif msg_type == 'system':
                    msg, color = data
                    self.log_message(f"[System] {msg}", color)
                elif msg_type == 'progress':
                    current, total = data
                    self._set_progress(current, total)
        except queue.Empty:
            pass
        finally:
            # Re-schedule the queue processor
            self.root.after(100, self.process_queue)

    def get_host_port(self):
        host = self.ip_entry.get()
        port_str = self.port_entry.get()
        if not port_str.isdigit():
            messagebox.showerror("Error", "Port must be a number")
            return None, None
        return host, int(port_str)

    def start_hosting(self):
        host, port = self.get_host_port()
        if not host or not port: return
        
        self.host_btn.config(state=tk.DISABLED)
        self.connect_btn.config(state=tk.DISABLED)
        self.update_status("Waiting...", "orange")
        self.log_message(f"[System] Waiting for connection on {host}:{port}...")
        
        self.node.start_hosting(host, port)

    def start_connecting(self):
        host, port = self.get_host_port()
        if not host or not port: return
        
        self.host_btn.config(state=tk.DISABLED)
        self.connect_btn.config(state=tk.DISABLED)
        self.update_status("Connecting...", "orange")
        self.log_message(f"[System] Connecting to {host}:{port}...")
        
        self.node.connect_to_host(host, port)

    def update_status(self, text, color):
        self.status_label.config(text=f"Connection: {text}", fg=color)

    def _set_progress(self, current, total):
        if total > 0:
            percentage = (current / total) * 100
            self.progress_bar['value'] = percentage
            if current >= total:
                # Reset progress bar slightly after finishing
                self.root.after(2000, lambda: self.progress_bar.config(value=0))

    def enable_chat_input(self):
        self.msg_entry.config(state=tk.NORMAL)
        self.send_btn.config(state=tk.NORMAL)
        self.send_file_btn.config(state=tk.NORMAL)
        self.host_btn.config(state=tk.DISABLED)
        self.connect_btn.config(state=tk.DISABLED)

    def send_message(self):
        if self.msg_entry['state'] == tk.DISABLED: return
        
        msg = self.msg_entry.get()
        if msg and self.node.connection:
            if self.node.send_message(msg):
                self.log_message(f"[You] {msg}")
                self.msg_entry.delete(0, tk.END)
            else:
                self.log_message("[System] Failed to send message.")

    def select_file(self):
        filepath = filedialog.askopenfilename(title="Select a file to send")
        if filepath:
            filename = os.path.basename(filepath)
            filesize = os.path.getsize(filepath)
            if self.node.send_file(filepath, filename, filesize):
                self.log_message(f"[You] Sending file: {filename} ({filesize} bytes)")
            else:
                self.log_message("[System] Failed to initiate file send.")

    def reset_buttons(self):
        self.host_btn.config(state=tk.NORMAL)
        self.connect_btn.config(state=tk.NORMAL)
        self.msg_entry.config(state=tk.DISABLED)
        self.send_btn.config(state=tk.DISABLED)
        self.send_file_btn.config(state=tk.DISABLED)

    def log_message(self, message, color=None):
        timestamp = datetime.now().strftime("%H:%M")
        formatted_message = f"[{timestamp}] {message}\n"
        
        self.chat_text.config(state=tk.NORMAL)
        if color:
            self.chat_text.tag_config(color, foreground=color)
            self.chat_text.insert(tk.END, formatted_message, color)
        else:
            self.chat_text.insert(tk.END, formatted_message)
        self.chat_text.config(state=tk.DISABLED)
        self.chat_text.yview(tk.END)

def main():
    root = tk.Tk()
    app = ChatApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
