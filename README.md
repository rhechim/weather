# Flask Weather Demo

Small Flask app that fetches current weather for a city using WeatherAPI.com.

Setup (Windows powershell):

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
# copy .env.example to .env and add your key
set-content .env -value "WEATHER_API_KEY=your_key_here"
python app.py
```

Open http://127.0.0.1:5000/ and enter a city name.
