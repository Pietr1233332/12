
## Weryfikacja
- `python -m unittest discover -s tests -q`: 86 testów zaliczonych.
- `python -m compileall -q app tests`: bez błędów składni.
- Dodano regresję sprawdzającą brak `num_predict` w wywołaniu BrainstormWorker i w payloadzie klienta Ollama.
- GUI i rzeczywista instancja Ollama wymagają sprawdzenia na Windows (PySide6 nie jest dostępny w środowisku przygotowawczym).
