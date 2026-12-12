

(() => {
  'use strict';
  const WMB = globalThis.WMB;

  class QwenAdapter extends WMB.BaseAdapter {
    constructor() {
      super({
        id: 'qwen',
        name: 'Qwen',
        selectors: {
          composer: [
            'textarea#chat-input',
            'textarea.chat-input',
            'textarea[placeholder*="Qwen" i]',
            'textarea[placeholder*="help" i]',
            'textarea[placeholder*="Message" i]',
            'textarea[placeholder*="Mensaje" i]',
            'div[contenteditable="true"][role="textbox"]',
            'textarea',
          ],
          sendButton: [
            'button#send-message-button',
            'button[aria-label="Send message"]',
            'button[aria-label*="Send" i]',
            'button[aria-label*="Enviar" i]',
            'button.send-button',
            'button[type="submit"]',
          ],
          assistantMessages: [
            '.qwen-chat-message-assistant .response-message-content',
            '.qwen-chat-message-assistant',
            '.response-message-content',
            '.chat-response-message',
            '[class*="assistant" i] .markdown-content-container',
            '.qwen-markdown',
          ],
          stopButton: [
            'button#stop-message-button',
            'button.stop-button',
            'button[class*="stop" i]',
            'button[aria-label="Stop"]',
            'button[aria-label*="Stop" i]',
            'button[aria-label*="Detener" i]',
            'button[aria-label*="Parar" i]',
          ],
          fileInput: ['input[type="file"]'],
        },
      });
    }

    matches(hostname) {
      return hostname === 'chat.qwen.ai' || hostname === 'qwen.ai' || hostname.endsWith('.qwen.ai');
    }

    getAssistantMessages() {
      const list = super.getAssistantMessages();
      return list.filter((el) => !list.some((other) => other !== el && el.contains(other)));
    }
  }

  WMB.registerAdapter(new QwenAdapter());
})();
