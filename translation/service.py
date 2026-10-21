class TranslationService:
    """Adapter preserving LiveTranslate's context and provider compatibility."""
    def __init__(self, translator, handler=None, consume_partial=False):
        self.translator = translator
        self.handler = handler
        self.consume_partial = consume_partial

    def submit(self, event):
        if event.final or self.consume_partial:
            if self.handler:
                self.handler(event)

    def translate(self, text):
        return self.translator.translate(text)
