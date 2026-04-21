from flask import Flask, request

app = Flask(__name__)

@app.route('/', methods=['POST'])
def webhook():
    print("\n===== ALERT RECEIVED =====", flush=True)
    print("Headers:", dict(request.headers), flush=True)
    print("Body:", request.get_data(as_text=True), flush=True)
    print("==========================\n", flush=True)
    return "OK", 200

app.run(host='0.0.0.0', port=5000)