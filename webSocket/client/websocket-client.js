/**
 * Cliente WebSocket para el Sistema Modular de Inventario.
 * 
 * Características:
 * - Autenticación con JWT (subprotocolo o query param)
 * - Reconexión automática con backoff exponencial
 * - Heartbeat/ping-pong automático
 * - Suscripción a múltiples canales
 * - Envío y recepción de mensajes
 * - Manejo de eventos del sistema (ventas, stock bajo, alertas)
 * 
 * Uso:
 *   const ws = new InventarioWebSocket('ws://localhost:8000/api/v1/ws/connect/1/ventas', 'TOKEN_JWT');
 *   ws.connect();
 *   ws.on('venta_nueva', (data) => console.log('Nueva venta:', data));
 */

class InventarioWebSocket {
  constructor(url, token = null, options = {}) {
    this.url = url;
    this.token = token;
    this.options = {
      reconnectInterval: options.reconnectInterval || 3000,
      maxReconnectAttempts: options.maxReconnectAttempts || 10,
      heartbeatInterval: options.heartbeatInterval || 30000,
      heartbeatTimeout: options.heartbeatTimeout || 10000,
      ...options,
    };

    this.ws = null;
    this.reconnectAttempts = 0;
    this.isConnected = false;
    this.isConnecting = false;
    this.heartbeatTimer = null;
    this.heartbeatTimeoutTimer = null;
    this.eventListeners = {};
    this.pendingMessages = [];
    this.channel = null;
    this.userId = null;

    // Extraer token de la URL si está presente
    if (!this.token && url.includes('token=')) {
      const urlParams = new URLSearchParams(url.split('?')[1]);
      this.token = urlParams.get('token');
    }
  }

  /**
   * Conectar al WebSocket
   */
  async connect() {
    if (this.isConnecting || this.isConnected) {
      return Promise.resolve();
    }

    this.isConnecting = true;

    try {
      const wsUrl = this.token ? `${this.url}?token=${encodeURIComponent(this.token)}` : this.url;
      this.ws = new WebSocket(wsUrl);

      this.ws.binaryType = 'arraybuffer';

      this.ws.onopen = (event) => {
        this.isConnected = true;
        this.isConnecting = false;
        this.reconnectAttempts = 0;
        this._startHeartbeat();
        this._flushPendingMessages();
        this._emit('connect', { url: this.url });
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          this._handleMessage(data);
        } catch (err) {
          console.error('Error parseando mensaje WebSocket:', err);
        }
      };

      this.ws.onclose = (event) => {
        this.isConnected = false;
        this._stopHeartbeat();
        this._emit('close', { code: event.code, reason: event.reason });
        
        // Reconectar automáticamente si no fue un cierre intencional
        if (event.code !== 1000 && this.reconnectAttempts < this.options.maxReconnectAttempts) {
          this.reconnectAttempts++;
          const delay = Math.min(this.options.reconnectInterval * Math.pow(2, this.reconnectAttempts - 1), 30000);
          console.log(`Reconectando en ${delay}ms... (intento ${this.reconnectAttempts})`);
          setTimeout(() => this.connect(), delay);
        } else if (event.code === 1000) {
          // Cierre intencional del servidor
          this._emit('close', { code: event.code, reason: event.reason });
        }
      };

      this.ws.onerror = (error) => {
        console.error('Error de WebSocket:', error);
        this._emit('error', error);
      };

    } catch (err) {
      this.isConnecting = false;
      this._emit('error', err);
      throw err;
    }
  }

  /**
   * Desconectar el WebSocket
   */
  disconnect() {
    this.isConnecting = false;
    this.isConnected = false;
    this._stopHeartbeat();
    this.reconnectAttempts = this.options.maxReconnectAttempts; // Evitar reconexión automática

    if (this.ws) {
      try {
        this.ws.close(1000, 'Cliente solicitó desconexión');
      } catch (err) {
        // Ignorar errores al cerrar
      }
      this.ws = null;
    }

    this._emit('disconnect');
  }

  /**
   * Enviar un mensaje a través del WebSocket
   */
  send(data) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      // Almacenar en cola para enviar después de reconectar
      this.pendingMessages.push(data);
      return false;
    }

    try {
      this.ws.send(JSON.stringify(data));
      return true;
    } catch (err) {
      console.error('Error enviando mensaje WebSocket:', err);
      this.pendingMessages.push(data);
      return false;
    }
  }

  /**
   * Suscribirse a un evento
   */
  on(event, callback) {
    if (!this.eventListeners[event]) {
      this.eventListeners[event] = [];
    }
    this.eventListeners[event].push(callback);
    
    // Devolver función para cancelar suscripción
    return () => {
      this.eventListeners[event] = this.eventListeners[event].filter(cb => cb !== callback);
    };
  }

  /**
   * Emitir un evento a los listeners
   */
  _emit(event, data) {
    if (this.eventListeners[event]) {
      this.eventListeners[event].forEach(cb => cb(data));
    }
  }

  /**
   * Manejar mensajes entrantes
   */
  _handleMessage(data) {
    // Emitir evento genérico
    this._emit('message', data);

    // Emitir evento específico por tipo
    if (data.type) {
      this._emit(data.type, data);
    }

    // Manejar mensajes del sistema
    switch (data.type) {
      case 'connection_established':
        this.channel = data.channel;
        this.userId = data.user_id;
        break;
      case 'pong':
        this._handlePong();
        break;
    }
  }

  /**
   * Enviar ping
   */
  _sendPing() {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({
        type: 'ping',
        timestamp: new Date().toISOString(),
      }));
    }
  }

  /**
   * Iniciar heartbeat
   */
  _startHeartbeat() {
    this._stopHeartbeat();
    this._sendPing();
    this.heartbeatTimer = setInterval(() => this._sendPing(), this.options.heartbeatInterval);
    this.heartbeatTimeoutTimer = setTimeout(() => {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        console.warn('Timeout de heartbeat, cerrando conexión');
        this.ws.close(1006, 'Timeout de heartbeat');
      }
    }, this.options.heartbeatTimeout);
  }

  /**
   * Detener heartbeat
   */
  _stopHeartbeat() {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    if (this.heartbeatTimeoutTimer) {
      clearTimeout(this.heartbeatTimeoutTimer);
      this.heartbeatTimeoutTimer = null;
    }
  }

  /**
   * Manejar pong
   */
  _handlePong() {
    if (this.heartbeatTimeoutTimer) {
      clearTimeout(this.heartbeatTimeoutTimer);
      this.heartbeatTimeoutTimer = null;
    }
  }

  /**
   * Enviar mensajes pendientes
   */
  _flushPendingMessages() {
    while (this.pendingMessages.length > 0) {
      const msg = this.pendingMessages.shift();
      this.send(msg);
    }
  }
}

// Exportar para uso en navegador o Node.js
if (typeof module !== 'undefined' && module.exports) {
  module.exports = InventarioWebSocket;
}
