import sys
import tkinter as tk
from tkinter import Canvas, filedialog
import re
from tkinter import Scrollbar
from PIL import Image

class LogicCircuitDrawer:
    def __init__(self, root):
        self.root = root
        self.root.title("Logic Circuit Drawer")
        self.canvas_width = 1200
        self.canvas_height = 600
        self.canvas_frame = tk.Frame(root)
        self.canvas_frame.pack(fill="both", expand=True)

        self.canvas = Canvas(self.canvas_frame, width=self.canvas_width, height=self.canvas_height, bg="white")
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.v_scroll = Scrollbar(self.canvas_frame, orient="vertical", command=self.canvas.yview)
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        self.h_scroll = Scrollbar(self.canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.h_scroll.grid(row=1, column=0, sticky="ew")

        self.canvas.config(yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set)

        self.create_ui()

        self.circuit_x_offset = 30  # Initial x position for the circuits
        self.circuit_y_offset = 100  # Initial y position for the circuits
        self.circuit_gap = 200  # Vertical gap between circuits

    def create_ui(self):
        self.input_label = tk.Label(self.root, text="Enter ASSIGN function:")
        self.input_label.pack(pady=5)

        self.input_entry = tk.Entry(self.root, width=80)
        self.input_entry.pack(pady=5)

        self.button_frame = tk.Frame(self.root)
        self.button_frame.pack(pady=10)

        self.generate_button = tk.Button(self.button_frame, text="Generate Circuit", command=self.generate_circuit)
        self.generate_button.pack(side=tk.LEFT, padx=5)

        self.clear_button = tk.Button(self.button_frame, text="Clear", command=self.clear_canvas)
        self.clear_button.pack(side=tk.LEFT, padx=5)

        self.save_jpg_button = tk.Button(self.button_frame, text="Save as JPG", command=lambda: self.save_as_image("jpg"))
        self.save_jpg_button.pack(side=tk.LEFT, padx=5)

        self.upload_button = tk.Button(self.button_frame, text="Upload .txt File", command=self.upload_file)
        self.upload_button.pack(side=tk.LEFT, padx=5)

    def clear_canvas(self):
        self.canvas.delete("all")
        self.circuit_x_offset = 30  # Reset the X offset for new drawing
        self.circuit_y_offset = 100  # Reset the Y offset for new drawing

    def draw_contact(self, x, y, label, contact_type="front"):
        self.canvas.create_text(x + 30, y - 10, text=label, font=("Arial", 7))
        self.canvas.create_line(x, y, x + 60, y)
        dot_x = x + 30
        symbol_x = dot_x + 10
        self.canvas.create_text(dot_x, y, text=".", font=("Arial", 8))

        if contact_type == "front":
            self.canvas.create_text(symbol_x, y - 3, text="v", font=("Arial", 13))
        elif contact_type == "back":
            self.canvas.create_text(symbol_x, y + 6, text="^", font=("Arial", 13))

        return x + 70

    def draw_series(self, x, y, elements):
        for element in elements:
            if isinstance(element, list):
                x = self.draw_expression(x, y, element)
            else:
                contact_type = "back" if element.startswith("~") else "front"
                label = element[1:] if contact_type == "back" else element
                x = self.draw_contact(x, y, label, contact_type)
        return x

    def draw_parallel(self, x, y, branches):
        branch_y_positions = [y + i * 60 for i in range(len(branches))]
        max_width = 0
        for i, branch in enumerate(branches):
            branch_y = branch_y_positions[i]
            self.canvas.create_line(x, y, x, branch_y)
            end_x = self.draw_expression(x + 50, branch_y, branch)
            self.canvas.create_line(end_x, branch_y, end_x, y)
            max_width = max(max_width, end_x - x)
        self.canvas.create_line(x, y, x + max_width, y)
        return x + max_width

    def parse_expression2(self, expression):
        stack = []
        for token in re.split(r"(\+|\*|\(|\))", expression):
            token = token.strip()
            if not token or token == "*":
                continue
            elif token == ')':
                current_stack = []
                while len(stack) > 0:
                    current_stack_token = stack.pop()
                    if current_stack_token == '(':
                        break
                    current_stack.append(current_stack_token)
                reversed_stack = list(reversed(current_stack))
                stack.append(reversed_stack)
            else:
                stack.append(token)
        return stack

    def draw_expression(self, x, y, expression):
        branches = []
        current_branch = []
        for item in expression:
            if item == "+":
                branches.append(current_branch)
                current_branch = []
            elif isinstance(item, list):
                current_branch.append(item)
            else:
                current_branch.append(item)
        if current_branch:
            branches.append(current_branch)

        if len(branches) > 1:
            return self.draw_parallel(x, y, branches)
        else:
            return self.draw_series(x, y, branches[0])

    def parse_assign_function(self, assign_func):
        assign_func = re.sub(r"\s+", "", assign_func)
        match = re.match(r"ASSIGN(.+)TO(.+);", assign_func)
        if match:
            expression = match.group(1).strip()
            output = match.group(2).strip()
            return expression, output
        return None

    def generate_circuit(self):
        self.clear_canvas()
        assign_func = self.input_entry.get()
        parsed = self.parse_assign_function(assign_func)
        if not parsed:
            self.canvas.create_text(self.canvas_width // 2, self.canvas_height // 2,
                                    text="Invalid ASSIGN function format", fill="red", font=("Arial", 14))
            return

        expression, output = parsed
        self.canvas.create_text(self.canvas_width // 2, 20, text=f"{assign_func}", font=("Arial", 10))
        self.canvas.create_text(self.canvas_width // 2, 50, text=f"Output: {output}", font=("Arial", 7))

        x, y = self.circuit_x_offset, self.circuit_y_offset
        parsed_expression = self.parse_expression2(expression)
        x = self.draw_expression(x, y, parsed_expression)

        rect_x_start = x + 70
        self.canvas.create_line(x, y, rect_x_start, y)
        self.canvas.create_rectangle(rect_x_start + 10, y - 10, rect_x_start + 70, y + 10)
        self.canvas.create_text(rect_x_start + 40, y, text=output, font=("Arial", 7))

        self.circuit_y_offset += self.circuit_gap  # Move down for the next circuit

        self.update_scroll_region()

    def update_scroll_region(self):
        # Dynamically update the scrollable region based on the content size
        self.canvas.config(scrollregion=self.canvas.bbox("all"))

    def save_as_image(self, format_type):
        file_path = filedialog.asksaveasfilename(defaultextension=f".{format_type}",
                                                 filetypes=[(f"{format_type.upper()} files", f"*.{format_type}"),
                                                            ("All files", "*.*")])
        if file_path:
            self.canvas.postscript(file="temp.eps", colormode='color')
            image = Image.open("temp.eps")
            image = image.resize((self.canvas_width, self.canvas_height))
            image.save(file_path, format=format_type.upper())
            self.canvas.create_text(self.canvas_width // 2, self.canvas_height - 20,
                                    text=f"Circuit saved as {format_type.upper()}!", fill="green", font=("Arial", 12))

    def upload_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        if file_path:
            with open(file_path, "r") as file:
                lines = file.readlines()
                for line in lines:
                    line = line.strip()
                    if line:
                        self.generate_circuit_from_line(line)

    def generate_circuit_from_line(self, assign_func):
        parsed = self.parse_assign_function(assign_func)
        if not parsed:
            return

        expression, output = parsed
        x, y = self.circuit_x_offset, self.circuit_y_offset
        parsed_expression = self.parse_expression2(expression)
        x = self.draw_expression(x, y, parsed_expression)

        rect_x_start = x + 70
        self.canvas.create_line(x, y, rect_x_start, y)
        self.canvas.create_rectangle(rect_x_start + 10, y - 10, rect_x_start + 70, y + 10)
        self.canvas.create_text(rect_x_start + 40, y, text=output, font=("Arial", 7))

        self.circuit_y_offset += self.circuit_gap  # Move down for the next circuit

        self.update_scroll_region()

if __name__ == "__main__":
    root = tk.Tk()
    app = LogicCircuitDrawer(root)
    root.mainloop()
