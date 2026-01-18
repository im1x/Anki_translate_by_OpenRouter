from aqt import gui_hooks, mw
from aqt.qt import *
import requests
import json
import threading

def init():
    gui_hooks.browser_menus_did_init.append(add_browser_menu)

def add_browser_menu(browser):
    action = QAction("Translate by OpenRouter", browser)
    action.triggered.connect(lambda: show_dialog(browser))
    browser.form.menuEdit.addSeparator()
    browser.form.menuEdit.addAction(action)

def show_dialog(browser):
    dialog = TranslationDialog(browser)
    dialog.exec()

class TranslationDialog(QDialog):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.setWindowTitle("Translate by OpenRouter")
        # Load config using collection config
        config = self.browser.col.get_config("translate_by_openrouter")
        if not config:
            config = {"api_key": "", "model": "openai/gpt-3.5-turbo", "from_lang": "", "to_lang": "", "source_field": "", "target_field": "", "max_translations": 3}
        self.api_key_edit = QLineEdit(config.get("api_key", ""))
        self.model_edit = QLineEdit(config.get("model", "openai/gpt-3.5-turbo"))
        self.from_lang_edit = QLineEdit(config.get("from_lang", ""))
        self.to_lang_edit = QLineEdit(config.get("to_lang", ""))
        self.api_key_edit = QLineEdit(config["api_key"])
        self.model_edit = QLineEdit(config["model"])
        self.from_lang_edit = QLineEdit(config["from_lang"])
        self.to_lang_edit = QLineEdit(config["to_lang"])
        # For fields, need to get current note fields
        self.source_combo = QComboBox()
        self.target_combo = QComboBox()
        self.update_fields()
        self.source_combo.setCurrentText(config["source_field"])
        self.target_combo.setCurrentText(config["target_field"])
        self.max_trans_edit = QSpinBox()
        self.max_trans_edit.setValue(config["max_translations"])
        self.start_btn = QPushButton("Start Translation")
        self.start_btn.clicked.connect(self.start_translation)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout = QVBoxLayout()
        
        # Neural Network Access Group
        layout.addWidget(QLabel("OpenRouter API Key:"))
        layout.addWidget(self.api_key_edit)
        layout.addWidget(QLabel("Model (e.g., openai/gpt-3.5-turbo):"))
        layout.addWidget(self.model_edit)
        
        # Language Selection Group
        lang_layout = QHBoxLayout()
        lang_layout.addWidget(QLabel("From Language (English, Russian, etc.):"))
        lang_layout.addWidget(self.from_lang_edit)
        lang_layout.addWidget(QLabel("To Language (English, Russian, etc.):"))
        lang_layout.addWidget(self.to_lang_edit)
        layout.addLayout(lang_layout)
        
        # Field Selection Group
        field_layout = QHBoxLayout()
        field_layout.addWidget(QLabel("Source Field:"))
        field_layout.addWidget(self.source_combo)
        field_layout.addWidget(QLabel("Target Field:"))
        field_layout.addWidget(self.target_combo)
        layout.addLayout(field_layout)
        
        # Translation Settings Group
        trans_layout = QHBoxLayout()
        trans_layout.addWidget(QLabel("Max Translations:"))
        trans_layout.addWidget(self.max_trans_edit)
        layout.addLayout(trans_layout)
        
        layout.addWidget(self.start_btn)
        layout.addWidget(QLabel("Log:"))
        layout.addWidget(self.log_text)
        self.setLayout(layout)
        # Set smaller window height
        self.resize(500, 350)


    def closeEvent(self, event):
        # Save config on close
        config = {
            "api_key": self.api_key_edit.text(),
            "model": self.model_edit.text(),
            "from_lang": self.from_lang_edit.text(),
            "to_lang": self.to_lang_edit.text(),
            "source_field": self.source_combo.currentText(),
            "target_field": self.target_combo.currentText(),
            "max_translations": self.max_trans_edit.value()
        }
        self.browser.col.set_config("translate_by_openrouter", config)
        event.accept()

    def update_fields(self):
        notes = self.get_selected_notes()
        if notes:
            note = self.browser.col.getNote(notes[0])
            fields = list(note.keys())
            self.source_combo.clear()
            self.target_combo.clear()
            self.source_combo.addItems(fields)
            self.target_combo.addItems(fields)

    def get_selected_notes(self):
        return self.browser.selectedNotes()

    def start_translation(self):
        # Disable button and show progress
        self.start_btn.setEnabled(False)
        self.start_btn.setText("Translating...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        
        # Save config
        config = {
            "api_key": self.api_key_edit.text(),
            "model": self.model_edit.text(),
            "from_lang": self.from_lang_edit.text(),
            "to_lang": self.to_lang_edit.text(),
            "source_field": self.source_combo.currentText(),
            "target_field": self.target_combo.currentText(),
            "max_translations": self.max_trans_edit.value()
        }
        self.browser.col.set_config("translate_by_openrouter", config)
        notes = self.get_selected_notes()
        if not notes:
            self.log("No notes selected.")
            return
        
        # Run translation in background thread
        thread = threading.Thread(target=self._do_translation, args=(config, notes))
        thread.start()
    
    def _do_translation(self, config, notes):
        all_words = set()
        note_words = {}
        for nid in notes:
            note = self.browser.col.getNote(nid)
            source_text = note[config["source_field"]]
            words = source_text.split()
            note_words[nid] = words
            all_words.update(words)
        if not all_words:
            self.log("No words in source fields.")
            return
        # Prompt
        prompt = f"Translate the following words from {config['from_lang']} to {config['to_lang']}. For each word, provide only the translations, up to {config['max_translations']}, separated by commas, without any additional text, explanations, or original word. Format the response as a list of 'word: translations' separated by semicolons. Example: word1: trans1, trans2; word2: trans3"
        prompt += "\nWords: " + ", ".join(sorted(all_words))
        # API call
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json"
        }
        data = {
            "model": config["model"],
            "messages": [{"role": "user", "content": prompt}]
        }
        try:
            response = requests.post(url, headers=headers, json=data)
            response.raise_for_status()
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            self.log(f"API Response: {content}")
            # Parse
            translations = {}
            parts = content.split(";")
            for part in parts:
                if ":" in part:
                    word, trans = part.split(":", 1)
                    word = word.strip()
                    trans = trans.strip()
                    translations[word] = trans
            # Put into target fields
            for nid, words in note_words.items():
                note = self.browser.col.getNote(nid)
                output = "\n".join(translations.get(word, 'not found') for word in words)
                note[config["target_field"]] = output
                note.flush()
            self.log("Translation completed.")
        except Exception as e:
            self.log(f"Error: {str(e)}")
        finally:
            # Re-enable button and hide progress
            self.start_btn.setEnabled(True)
            self.start_btn.setText("Start Translation")
            self.progress_bar.setVisible(False)

    def log(self, msg):
        self.log_text.append(msg)

init()