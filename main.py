import os
import json
import queue
import tkinter as tk
from tkinter import scrolledtext, messagebox, filedialog, ttk
from datetime import datetime
from network import P2PNode

class ChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title("P2P Encrypted Chat & File Exchanger")
        self.root.geometry("700x550")
        
        # Handle graceful shutdown
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # --- Dark Mode Styling Tokens ---
        self.bg_main = "#1e1e2e"       # Catppuccin Mocha Base
        self.bg_sec = "#181825"        # Catppuccin Mocha Mantle
        self.fg_main = "#cdd6f4"       # Catppuccin Mocha Text
        self.accent_color = "#89b4fa"  # Catppuccin Mocha Blue
        self.entry_bg = "#313244"      # Catppuccin Mocha Surface0
        self.btn_active = "#b4befe"    # Catppuccin Mocha Lavender
        
        self.root.configure(bg=self.bg_main)
        
        # Configure global ttk styles for progressbar
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TProgressbar", 
                        troughcolor=self.entry_bg, 
                        background=self.accent_color, 
                        bordercolor=self.bg_main, 
                        lightcolor=self.accent_color, 
                        darkcolor=self.accent_color)
        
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

        # Load settings
        default_ip = "127.0.0.1"
        default_port = "5000"
        if os.path.exists("settings.json"):
            try:
                with open("settings.json", "r") as f:
                    data = json.load(f)
                    default_ip = data.get("ip", default_ip)
                    default_port = str(data.get("port", default_port))
            except Exception:
                pass

        # Reusable styles
        lbl_style = {"bg": self.bg_main, "fg": self.fg_main, "font": ("Segoe UI", 10)}
        entry_style = {"bg": self.entry_bg, "fg": self.fg_main, "insertbackground": self.fg_main, 
                       "relief": tk.FLAT, "font": ("Segoe UI", 10), "highlightthickness": 1, 
                       "highlightbackground": self.bg_sec, "highlightcolor": self.accent_color}
        self.btn_style = {"bg": self.accent_color, "fg": "#11111b", "activebackground": self.btn_active, 
                     "activeforeground": "#11111b", "disabledforeground": "#a6adc8", "relief": tk.FLAT, 
                     "font": ("Segoe UI", 10, "bold"), "cursor": "hand2"}

        # Top Frame for Connection
        top_frame = tk.Frame(root, bg=self.bg_main)
        top_frame.pack(padx=20, pady=20, fill=tk.X)

        tk.Label(top_frame, text="IP:", **lbl_style).pack(side=tk.LEFT)
        self.ip_entry = tk.Entry(top_frame, width=15, **entry_style)
        self.ip_entry.insert(0, default_ip)
        self.ip_entry.pack(side=tk.LEFT, padx=(5, 15), ipady=4)

        tk.Label(top_frame, text="Port:", **lbl_style).pack(side=tk.LEFT)
        self.port_entry = tk.Entry(top_frame, width=8, **entry_style)
        self.port_entry.insert(0, default_port)
        self.port_entry.pack(side=tk.LEFT, padx=(5, 15), ipady=4)

        self.connect_btn = tk.Button(top_frame, text="Connect", command=self.start_connecting, **self.btn_style)
        self.connect_btn.pack(side=tk.LEFT, padx=(0, 5), ipadx=10, ipady=3)

        self.host_btn = tk.Button(top_frame, text="Host", command=self.start_hosting, **self.btn_style)
        self.host_btn.pack(side=tk.LEFT, ipadx=10, ipady=3)

        # Secure Connection Status Label
        self.status_label = tk.Label(top_frame, text="Connection: Disconnected", bg=self.bg_main, fg="#f38ba8", font=("Segoe UI", 10, "bold"))
        self.status_label.pack(side=tk.RIGHT, padx=(10, 0))

        # Middle Frame for Chat
        chat_frame = tk.Frame(root, bg=self.bg_main)
        chat_frame.pack(padx=20, pady=(0, 10), fill=tk.BOTH, expand=True)

        self.chat_text = scrolledtext.ScrolledText(chat_frame, state=tk.DISABLED, bg=self.bg_sec, fg=self.fg_main, 
                                                   insertbackground=self.fg_main, relief=tk.FLAT, font=("Consolas", 10), 
                                                   padx=15, pady=15)
        self.chat_text.pack(fill=tk.BOTH, expand=True)

        # Progress Frame
        self.progress_frame = tk.Frame(root, bg=self.bg_main)
        self.progress_frame.pack(padx=20, pady=(0, 10), fill=tk.X)
        self.progress_bar = ttk.Progressbar(self.progress_frame, orient='horizontal', mode='determinate', length=100)
        self.progress_bar.pack(fill=tk.X)

        # Bottom Frame for Input
        bottom_frame = tk.Frame(root, bg=self.bg_main)
        bottom_frame.pack(padx=20, pady=(0, 20), fill=tk.X)

        self.msg_entry = tk.Entry(bottom_frame, state=tk.DISABLED, bg=self.entry_bg, fg=self.fg_main, 
                                  insertbackground=self.fg_main, relief=tk.FLAT, font=("Segoe UI", 11), 
                                  disabledbackground=self.bg_sec)
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10), ipady=6)
        self.msg_entry.bind("<Return>", lambda event: self.send_message())

        self.send_btn = tk.Button(bottom_frame, text="Send", width=10, command=self.send_message, state=tk.DISABLED, **self.btn_style)
        self.send_btn.pack(side=tk.LEFT, padx=(0, 5), ipady=4)
        
        self.send_file_btn = tk.Button(bottom_frame, text="Send File", width=10, command=self.select_file, state=tk.DISABLED, **self.btn_style)
        self.send_file_btn.pack(side=tk.LEFT, ipady=4)
        
        # Start GUI queue processing loop
        self.root.after(100, self.process_queue)

    def on_closing(self):
        # Auto-save connection settings
        try:
            settings = {
                "ip": self.ip_entry.get(),
                "port": self.port_entry.get()
            }
            with open("settings.json", "w") as f:
                json.dump(settings, f)
        except Exception as e:
            print(f"Failed to save settings: {e}")
            
        # Cleanly disconnect
        if self.node:
            self.node.close_connection()
            
        self.root.destroy()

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
        color_map = {
            "green": "#a6e3a1",  # Catppuccin Green
            "red": "#f38ba8",    # Catppuccin Red
            "orange": "#fab387"  # Catppuccin Peach
        }
        hex_color = color_map.get(color, color)
        self.status_label.config(text=f"Connection: {text}", fg=hex_color)

    def _set_progress(self, current, total):
        if total > 0:
            percentage = (current / total) * 100
            self.progress_bar['value'] = percentage
            if current >= total:
                self.root.after(2000, lambda: self.progress_bar.config(value=0))

    def enable_chat_input(self):
        self.msg_entry.config(state=tk.NORMAL)
        self.send_btn.config(state=tk.NORMAL, bg=self.accent_color)
        self.send_file_btn.config(state=tk.NORMAL, bg=self.accent_color)
        self.host_btn.config(state=tk.DISABLED, bg=self.bg_sec)
        self.connect_btn.config(state=tk.DISABLED, bg=self.bg_sec)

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
        self.host_btn.config(state=tk.NORMAL, bg=self.accent_color)
        self.connect_btn.config(state=tk.NORMAL, bg=self.accent_color)
        self.msg_entry.config(state=tk.DISABLED)
        self.send_btn.config(state=tk.DISABLED, bg=self.bg_sec)
        self.send_file_btn.config(state=tk.DISABLED, bg=self.bg_sec)

    def log_message(self, message, color=None):
        timestamp = datetime.now().strftime("%H:%M")
        
        # Color mapping for system statuses
        color_map = {
            "green": "#a6e3a1",
            "red": "#f38ba8",
            "orange": "#fab387"
        }
        
        # Semantic coloring for different chat entities
        if color:
            hex_color = color_map.get(color, color)
        elif "[You]" in message:
            hex_color = "#89b4fa" # Blue
        elif "[Peer]" in message:
            hex_color = "#cba6f7" # Mauve/Purple
        elif "[System]" in message:
            hex_color = "#f9e2af" # Yellow
        else:
            hex_color = self.fg_main

        formatted_message = f"[{timestamp}] {message}\n"
        
        self.chat_text.config(state=tk.NORMAL)
        self.chat_text.tag_config(hex_color, foreground=hex_color)
        self.chat_text.insert(tk.END, formatted_message, hex_color)
        self.chat_text.config(state=tk.DISABLED)
        self.chat_text.yview(tk.END)

def main():
    root = tk.Tk()
    app = ChatApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
