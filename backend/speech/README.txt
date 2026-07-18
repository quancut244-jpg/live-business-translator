PROJECT STRUCTURE

adapted_speech_pipeline/
├── translation_service.py
├── tts_service.py
├── speech_pipeline.py
├── requirements.txt
└── piper_voices/
    ├── en_US-lessac-medium.onnx
    ├── en_US-lessac-medium.onnx.json
    ├── vi_VN-vais1000-medium.onnx
    └── vi_VN-vais1000-medium.onnx.json

MAC SETUP

1. Open Terminal in this folder.
2. Activate your existing virtual environment.
3. Install requirements:

   python3 -m pip install -r requirements.txt

4. Download voices into the correct folder:

   cd piper_voices
   python3 -m piper.download_voices en_US-lessac-medium
   python3 -m piper.download_voices vi_VN-vais1000-medium
   cd ..

5. Test the complete pipeline:

   python3 speech_pipeline.py

The first translation run downloads the NLLB model from Hugging Face.
