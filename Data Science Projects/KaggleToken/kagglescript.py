import os
import zipfile
from pathlib import Path

def get_kaggle_api(main_folder_name="Data Science Projects"):
    """
    Configures Kaggle authentication using the OAuth token environment variable
    and returns an authenticated Kaggle API instance.
    """
    # CRITICAL: Provide the exact token string Kaggle provided you here
    OAUTH_TOKEN = "KGAT_c69df021fb6e8e185a4d74a282634a95"
    
    # Set the environment variable required for newer OAuth authentication tokens
    os.environ['KAGGLE_API_TOKEN'] = OAUTH_TOKEN
    
    # Import Kaggle ONLY AFTER setting the environment variable above
    from kaggle.api.kaggle_api_extended import KaggleApi
    
    # Initialize and authenticate the API
    api = KaggleApi()
    api.authenticate()
    
    print(f"✅ Kaggle authenticated successfully via OAuth Token")
    return api

def download_and_extract(api, competition_name):
    """
    Automatically creates a 'Data' folder in the current directory,
    downloads the competition files directly into it, extracts them, and removes the zip.
    """
    current_dir = Path(os.getcwd())
    output_dir = current_dir / "Data"
    
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"📁 Target folder ready")
    
    print(f"📥 Downloading '{competition_name}' from Kaggle...")
    api.competition_download_files(competition_name, path=str(output_dir))
    
    zip_path = output_dir / f"{competition_name}.zip"
    if zip_path.exists():
        print("📂 Extracting files...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(output_dir)
        
        zip_path.unlink()
        print(f"🚀 Success! Clean dataset ready")
    else:
        print(f"⚠️ Warning: Expected zip file at {zip_path} was not found.")
