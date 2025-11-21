# -*- coding: utf-8 -*-
import sys
import os
from time import time
from flask import Flask, jsonify, request, render_template
from flask_cors import CORS
from flask_socketio import SocketIO, emit  # <--- NUEVO IMPORT

from blockchain import Blockchain, FOUNDER_PRIVATE_KEY
from keys import Keys

# Configuración de carpetas
app = Flask(__name__, 
            static_folder='static',
            static_url_path='/static',
            template_folder='templates')

app.config['SECRET_KEY'] = 'secreto_seguro_blockchain' # Necesario para sockets
CORS(app) 
# <--- INICIAMOS SOCKETIO
socketio = SocketIO(app, cors_allowed_origins="*")

blockchain = Blockchain()
alias_registry = {}

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "OK", "message": "Simulador Activo", "difficulty": 4}), 200

@app.route('/')
def get_index():
    return render_template('index.html')

@app.route('/faucet', methods=['POST'])
def faucet_funds():
    values = request.get_json()
    if not values: return jsonify({'message': 'Error JSON'}), 400
    
    recipient = values.get('recipient_address')
    key = values.get('admin_private_key')
    
    if not recipient or not key: return jsonify({'message': 'Faltan datos'}), 400
    if key != FOUNDER_PRIVATE_KEY: return jsonify({'message': 'Llave Incorrecta'}), 401

    success, msg = blockchain.issue_faucet_funds(recipient)
    if not success: return jsonify({'message': msg}), 500

    # <--- AVISO EN TIEMPO REAL
    socketio.emit('actualizacion_mempool', {'msg': 'Faucet utilizado'})
    
    return jsonify({'message': 'Exito! ' + str(msg)}), 200

@app.route('/register_alias', methods=['POST'])
def register_alias():
    values = request.get_json()
    alias = values.get('alias')
    pub = values.get('public_key')
    if not alias or not pub: return jsonify({'message': 'Faltan datos'}), 400
    
    alias_registry[alias] = pub
    return jsonify({'message': 'Alias registrado'}), 201

@app.route('/aliases', methods=['GET'])
def get_aliases(): return jsonify(alias_registry), 200

@app.route('/transactions/verify_only', methods=['POST'])
def verify_transaction_only():
    v = request.get_json()
    try: amt = int(v['amount'])
    except: return jsonify({'valid': False, 'error': 'Monto invalido'}), 400
        
    success, msg = blockchain.verify_transaction(v['sender_pub'], v['recipient'], amt, v['signature'])
    if not success: return jsonify({'valid': False, 'error': msg}), 400
    return jsonify({'valid': True, 'message': msg}), 200

@app.route('/transactions/new', methods=['POST'])
def new_transaction():
    v = request.get_json()
    try: amt = int(v['amount'])
    except: return jsonify({'message': 'Monto invalido'}), 400
        
    success, msg = blockchain.new_transaction(v['sender_pub'], v['recipient'], amt, v['signature'])
    if not success: return jsonify({'message': msg}), 400

    # <--- AVISO EN TIEMPO REAL
    socketio.emit('actualizacion_mempool', {'msg': 'Nueva Tx pendiente'})

    return jsonify({'message': msg}), 201

@app.route('/mine', methods=['POST'])
def mine():
    v = request.get_json()
    miner = v.get('miner_address')
    if not miner: return jsonify({'message': 'Falta miner_address'}), 400

    blockchain.node_id = miner
    last_block = blockchain.last_block
    
    nonce = blockchain.proof_of_work(last_block, time())
    block = blockchain._new_block(blockchain._hash(last_block), nonce, current_time=time())

    response = {
        'message': "Nuevo bloque minado!",
        'index': block['index'],
        'hash': blockchain._hash(block)
    }
    
    # <--- AVISO EN TIEMPO REAL
    socketio.emit('bloque_minado', {'index': block['index'], 'miner': miner})
    
    return jsonify(response), 200

# Rutas de lectura
@app.route('/chain', methods=['GET'])
def full_chain(): return jsonify({'chain': blockchain.chain, 'length': len(blockchain.chain)}), 200

@app.route('/mempool', methods=['GET'])
def get_mempool(): return jsonify(blockchain.mempool), 200

@app.route('/balances', methods=['GET'])
def get_all_balances(): return jsonify(blockchain.get_all_balances()), 200

@app.route('/leaders', methods=['GET'])
def get_leaders(): return jsonify(blockchain.get_leaders()), 200

@app.route('/validate', methods=['GET'])
def validate_chain():
    valid = blockchain.is_chain_valid()
    return jsonify({'valid': valid, 'message': 'Valida' if valid else 'Invalida'}), 200 if valid else 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"Iniciando con WebSockets en puerto {port}...")
    # <--- IMPORTANTE: socketio.run en lugar de app.run
    socketio.run(app, host='0.0.0.0', port=port, debug=True, allow_unsafe_werkzeug=True)