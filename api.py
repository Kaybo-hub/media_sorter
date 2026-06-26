import threading
from flask import Flask, jsonify, render_template_string, request
from tkinter import Tk, filedialog
import face_sorter

api = Flask(__name__)

source = ""
destination = ""

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Media Sorter</title>
</head>
<body>
    <h1 style="text-align: center;">Media Sorter</h1>
    <button onclick="chooseDirectory('input-display')">Select Input Directory</button>
    <p id="input-display">No folder selected</p>

    <button onclick="chooseDirectory('output-display')">Select Output Directory</button>
    <p id="output-display">No folder selected</p>

    <input type="checkbox" id="moveToggle", name="box" value="no">
    <label for="moveToggle">Move files?</label> 

    <button id="sortButton" onclick="runMedia()" disabled>Sort Media</button>

    <script>
        let source = "";
        let destination = "";

        const btn = document.getElementById("sortButton");
        const toggle = document.getElementById("moveToggle");

        function updateButton() {
            btn.disabled = !(source && destination);
        }

        function toggleMove() {

        }

        async function chooseDirectory(targetId) {
            try {
                let response = await fetch('/pick-path');
                let data = await response.json();
                if (data.path) {
                    if (targetId == "input-display"){
                        source = data.path;
                    }
                    else if (targetId == "output-display"){
                        destination = data.path;
                    }
                    document.getElementById(targetId).innerText = "Selected: " + data.path;
                    updateButton();
                }
            } catch (error) {
                console.error("Error fetching directory:", error);
            }
        }

        async function runMedia() {
            await fetch('/sort-media', {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    source: source,
                    destination: destination,
                    move: toggle.checked
                })
            });
        }
    </script>
</body>
</html>
"""

def Open_tk_dialog(result_list):
    root = Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    selected_dir = filedialog.askdirectory()
    root.destroy()
    result_list.append(selected_dir)

@api.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@api.route('/pick-path')
def pick_folder():
    result = []
    thread = threading.Thread(target=Open_tk_dialog, args=(result,))
    thread.start()
    thread.join()

    return jsonify({"path": result[0] if result else None})

@api.route('/sort-media', methods=['POST'])
def sort_media():
    data = request.get_json()

    source = data["source"]
    destination = data["destination"]
    move = data["move"]

    face_sorter.main(source, destination, move)

    return jsonify({"success": True})

if __name__ == '__main__':
    api.run(debug=True, use_reloader=False)
