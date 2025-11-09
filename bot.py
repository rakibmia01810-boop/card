import random
import re
import json
import os
import requests
from datetime import datetime, timedelta
from collections import defaultdict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
import logging

# Bot Token
BOT_TOKEN = "8401849776:AAETzH8PvgLXkQM8giyCf4HSuQxIrcKeB0Q"

# Admin IDs - Add your Telegram user ID here (you can get it from @userinfobot)
ADMIN_IDS = [7127437250]  # Example: [123456789, 987654321]

# Data storage files
STATS_FILE = 'bot_stats.json'
BINS_FILE = 'bot_bins.json'
CONFIG_FILE = 'bot_config.json'

# Default configuration
DEFAULT_CONFIG = {
    'daily_generation_limit': 5  # Default: 5 attempts per day
}

def load_config():
    """Load configuration from file"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return {**DEFAULT_CONFIG, **config}  # Merge with defaults
        except Exception as e:
            print(f"Error loading config: {str(e)}")
    return DEFAULT_CONFIG.copy()

def save_config():
    """Save configuration to file"""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(bot_config, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving config: {str(e)}")

# Load configuration on startup
bot_config = load_config()

def load_stats():
    """Load statistics from file"""
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Convert sets and defaultdicts
                stats = {
                    'total_users': set(data.get('total_users', [])),
                    'total_commands': data.get('total_commands', 0),
                    'cards_generated': data.get('cards_generated', 0),
                    'cards_checked': data.get('cards_checked', 0),
                    'addresses_generated': data.get('addresses_generated', 0),
                    'commands_count': defaultdict(int, data.get('commands_count', {})),
                    'users_by_date': defaultdict(int, data.get('users_by_date', {})),
                    'user_daily_cards': defaultdict(int, data.get('user_daily_cards', {})),
                    'user_daily_attempts': defaultdict(int, data.get('user_daily_attempts', {})),
                    'start_time': datetime.fromisoformat(data.get('start_time', datetime.now().isoformat()))
                }
                return stats
        except Exception as e:
            print(f"Error loading stats: {str(e)}")
    
    # Return default stats if file doesn't exist or error
    return {
        'total_users': set(),
        'total_commands': 0,
        'cards_generated': 0,
        'cards_checked': 0,
        'addresses_generated': 0,
        'commands_count': defaultdict(int),
        'users_by_date': defaultdict(int),
        'user_daily_cards': defaultdict(int),
        'user_daily_attempts': defaultdict(int),
        'start_time': datetime.now()
    }

def save_stats():
    """Save statistics to file"""
    try:
        # Clean old daily card data (keep only last 7 days)
        today = datetime.now().strftime('%Y-%m-%d')
        cleaned_daily_cards = {}
        for key, value in bot_stats['user_daily_cards'].items():
            user_id, date = key.split('_')
            # Keep only today and last 6 days
            if date >= (datetime.now() - timedelta(days=6)).strftime('%Y-%m-%d'):
                cleaned_daily_cards[key] = value
        
        # Clean old daily attempts data (keep only last 7 days)
        # Key format: "user_id_YYYY-MM-DD"
        cleaned_daily_attempts = {}
        cutoff_date = (datetime.now() - timedelta(days=6)).strftime('%Y-%m-%d')
        for key, value in bot_stats['user_daily_attempts'].items():
            # Key format: "user_id_YYYY-MM-DD"
            if '_' in key:
                # Split by '_', date should be the last part (YYYY-MM-DD)
                parts = key.split('_', 1)  # Split only on first underscore
                if len(parts) == 2:
                    date_str = parts[1]  # Date is the second part
                    # Validate it's a date format (YYYY-MM-DD)
                    if len(date_str) == 10 and date_str.count('-') == 2:
                        try:
                            # Validate it's a valid date
                            datetime.strptime(date_str, '%Y-%m-%d')
                            if date_str >= cutoff_date:
                                cleaned_daily_attempts[key] = value
                        except ValueError:
                            # Invalid date format, keep it for safety
                            cleaned_daily_attempts[key] = value
                    else:
                        # Not a date format, keep it (might be old format)
                        cleaned_daily_attempts[key] = value
                else:
                    # Can't parse, keep it
                    cleaned_daily_attempts[key] = value
            else:
                # No underscore, keep it
                cleaned_daily_attempts[key] = value
        
        data = {
            'total_users': list(bot_stats['total_users']),
            'total_commands': bot_stats['total_commands'],
            'cards_generated': bot_stats['cards_generated'],
            'cards_checked': bot_stats['cards_checked'],
            'addresses_generated': bot_stats['addresses_generated'],
            'commands_count': dict(bot_stats['commands_count']),
            'users_by_date': dict(bot_stats['users_by_date']),
            'user_daily_cards': cleaned_daily_cards,
            'user_daily_attempts': cleaned_daily_attempts,
            'start_time': bot_stats['start_time'].isoformat()
        }
        with open(STATS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving stats: {str(e)}")

def load_bins():
    """Load BINs from file"""
    if os.path.exists(BINS_FILE):
        try:
            with open(BINS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return {
                    'visa': [tuple(b) for b in data.get('visa', [])],
                    'mastercard': [tuple(b) for b in data.get('mastercard', [])],
                    'amex': [tuple(b) for b in data.get('amex', [])],
                    'discover': [tuple(b) for b in data.get('discover', [])]
                }
        except Exception as e:
            print(f"Error loading BINs: {str(e)}")
    
    # Return empty BINs if file doesn't exist or error
    return {
        'visa': [],
        'mastercard': [],
        'amex': [],
        'discover': []
    }

def save_bins():
    """Save BINs to file"""
    try:
        data = {
            'visa': [list(b) for b in common_bins['visa']],
            'mastercard': [list(b) for b in common_bins['mastercard']],
            'amex': [list(b) for b in common_bins['amex']],
            'discover': [list(b) for b in common_bins['discover']]
        }
        with open(BINS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving BINs: {str(e)}")

# Load data on startup
bot_stats = load_stats()
common_bins = load_bins()

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)



class VCCGenerator:
    def __init__(self):
        self.card_types = {
            'visa': r'^4[0-9]{12}(?:[0-9]{3})?$',
            'mastercard': r'^5[1-5][0-9]{14}$',
            'amex': r'^3[47][0-9]{13}$',
            'discover': r'^6(?:011|5[0-9]{2})[0-9]{12}$'
        }
    
    def rand(self, min_val, max_val):
        """Generate random number (matching visatk.com/vcc algorithm)"""
        if min_val == 0:
            # Website: Math.floor(Math.random() * max_val + 0) = 0 to max_val-1
            return random.randint(0, max_val - 1)
        # Website: Math.floor(Math.random() * (max_val - min_val + 1)) + min_val
        return random.randint(min_val, max_val)
    
    def strrev(self, s):
        """Reverse string"""
        return s[::-1]
    
    def pad(self, num, length):
        """Pad number with zeros"""
        return str(num).zfill(length)
    
    def detect_card_type(self, card_number):
        """Detect card type from number"""
        for card_type, pattern in self.card_types.items():
            if re.match(pattern, card_number):
                return card_type
        return "unknown"
    
    def make_cc(self, bin_number, length=16):
        """Generate credit card number using Luhn algorithm (matching visatk.com/vcc)"""
        card = ""
        
        # Process BIN character by character (exactly like website)
        for char in bin_number:
            if len(card) < length - 1:
                if char.lower() == 'x':
                    card += str(self.rand(0, 9))
                else:
                    card += char
        
        # Fill remaining digits with random numbers
        while len(card) < length - 1:
            card += str(self.rand(0, 9))
        
        # Calculate Luhn check digit (exactly matching website algorithm)
        reversed_card = self.strrev(card)
        total = 0
        r = 0
        
        # Process in pairs: (0,1), (2,3), (4,5), etc. (matching website loop)
        while r < length - 1:
            # Even position: multiply by 2, if >9 subtract 9
            digit = int(reversed_card[r]) * 2
            if digit > 9:
                digit -= 9
            total += digit
            
            # Odd position (if not last): add directly
            if r != length - 2:
                total += int(reversed_card[r + 1])
            
            r += 2
        
        # Calculate check digit (matching website formula)
        check_digit = (10 * ((total // 10) + 1) - total) % 10
        if not str(check_digit).isdigit():
            check_digit = ""
        card += str(check_digit)
        
        return card
    
    def generate_date(self, month=None, year=None):
        """Generate expiry date (random or custom)"""
        if month is not None and year is not None:
            # Use custom date
            month_str = self.pad(int(month), 2)
            return f"{month_str}|{year}"
        else:
            # Generate random date (matching visatk.com/vcc)
            month = self.pad(self.rand(1, 12), 2)
            current_year = datetime.now().year
            year = current_year + self.rand(2, 5)
            return f"{month}|{year}"
    
    def generate_cvv(self, length=16):
        """Generate CVV"""
        if length == 15:  # Amex
            return str(self.rand(0, 9)) + str(self.rand(0, 9)) + str(self.rand(0, 9)) + str(self.rand(0, 9))
        else:
            return str(self.rand(0, 9)) + str(self.rand(0, 9)) + str(self.rand(0, 9))
    
    def generate_cards(self, bin_number, quantity=1, include_date=True, include_cvv=True, custom_month=None, custom_year=None):
        """Generate multiple credit cards"""
        # Clean BIN first
        bin_number = bin_number.replace(' ', '').replace('X', 'x').upper()
        bin_number = re.sub(r'[^0-9xX]', '', bin_number)
        
        if len(bin_number) < 6:
            return None, "BIN must be at least 6 digits!"
        
        # Determine card length based on BIN (check first digit or first few digits)
        # If BIN starts with 3, likely Amex (15 digits), otherwise 16 digits
        if bin_number.startswith('3') and (len(bin_number) <= 2 or bin_number[1] in ['4', '7']):
            length = 15
        else:
            length = 16
        
        # If BIN is longer than card length, truncate it
        # If BIN is shorter, fill with 'x' for random digits
        if len(bin_number) > length - 1:
            # Truncate to card length - 1 (last digit is check digit)
            bin_number = bin_number[:length - 1]
        else:
            # Fill BIN with 'x' if needed to reach card length - 1
            while len(bin_number) < length - 1:
                bin_number += 'x'
        
        cards = []
        for _ in range(quantity):
            card_number = self.make_cc(bin_number, length)
            card_info = card_number
            
            if include_date:
                card_info += "|" + self.generate_date(custom_month, custom_year)
            
            if include_cvv:
                card_info += "|" + self.generate_cvv(length)
            
            cards.append(card_info)
        
        return cards, None
    
    def validate_luhn(self, card_number):
        """Validate credit card number using Luhn algorithm"""
        # Remove spaces and non-digits
        card_number = re.sub(r'[^0-9]', '', card_number)
        
        if not card_number or len(card_number) < 13:
            return False, "Card number too short"
        
        # Reverse the card number
        reversed_card = self.strrev(card_number)
        total = 0
        
        for i in range(len(reversed_card)):
            if i % 2 == 0:
                digit = int(reversed_card[i]) * 2
                if digit > 9:
                    digit -= 9
                total += digit
            else:
                total += int(reversed_card[i])
        
        is_valid = (total % 10) == 0
        return is_valid, "Valid" if is_valid else "Invalid Luhn check"
    
    def check_expiry_date(self, month, year):
        """Check if expiry date is valid"""
        try:
            month = int(month)
            year = int(year)
            
            if month < 1 or month > 12:
                return False, "Invalid month (must be 1-12)"
            
            current_date = datetime.now()
            current_year = current_date.year
            current_month = current_date.month
            
            # Handle 2-digit years
            if year < 100:
                year += 2000
            
            if year < current_year:
                return False, "Card expired"
            elif year == current_year and month < current_month:
                return False, "Card expired"
            elif year > current_year + 20:
                return False, "Invalid year (too far in future)"
            
            return True, "Valid"
        except ValueError:
            return False, "Invalid date format"
    
    def check_cvv_format(self, cvv, card_length):
        """Check CVV format"""
        if not cvv or not cvv.isdigit():
            return False, "CVV must be numeric"
        
        if card_length == 15:  # Amex
            if len(cvv) == 4:
                return True, "Valid"
            else:
                return False, "Amex CVV must be 4 digits"
        else:  # Visa, Mastercard, etc.
            if len(cvv) == 3:
                return True, "Valid"
            else:
                return False, "CVV must be 3 digits"
    
    def check_card(self, card_input):
        """Check a credit card (format: card|mm|yyyy|cvv or just card)"""
        # Parse card input
        parts = card_input.split('|')
        card_number = parts[0].strip()
        
        # Clean card number
        card_number_clean = re.sub(r'[^0-9]', '', card_number)
        
        if not card_number_clean or len(card_number_clean) < 13:
            return {
                'valid': False,
                'error': 'Invalid card number format. Card number must be at least 13 digits.'
            }
        
        if len(card_number_clean) > 19:
            return {
                'valid': False,
                'error': 'Invalid card number format. Card number cannot exceed 19 digits.'
            }
        
        # Detect card type
        card_type = self.detect_card_type(card_number_clean)
        card_length = len(card_number_clean)
        
        # Extract BIN (first 6 digits)
        bin_number = card_number_clean[:6] if len(card_number_clean) >= 6 else card_number_clean
        
        # Validate card length based on type
        length_valid = True
        length_msg = "Valid"
        if card_type == 'amex' and card_length != 15:
            length_valid = False
            length_msg = f"Amex cards must be 15 digits (found {card_length})"
        elif card_type in ['visa', 'mastercard', 'discover'] and card_length != 16:
            if card_type == 'visa' and card_length == 13:
                length_valid = True  # Visa can be 13 or 16 digits
                length_msg = "Valid (Visa can be 13 or 16 digits)"
            else:
                length_valid = False
                length_msg = f"{card_type.capitalize()} cards must be 16 digits (found {card_length})"
        elif card_type == 'unknown' and card_length not in [13, 15, 16]:
            length_valid = False
            length_msg = f"Card length should be 13, 15, or 16 digits (found {card_length})"
        
        # Validate Luhn
        luhn_valid, luhn_msg = self.validate_luhn(card_number_clean)
        
        result = {
            'card_number': card_number_clean,
            'card_type': card_type,
            'bin': bin_number,
            'card_length': card_length,
            'length_valid': length_valid,
            'length_message': length_msg,
            'luhn_valid': luhn_valid,
            'luhn_message': luhn_msg,
            'expiry_valid': None,
            'expiry_message': None,
            'expiry_date': None,
            'cvv_valid': None,
            'cvv_message': None,
            'cvv': None,
            'overall_valid': luhn_valid and length_valid
        }
        
        # Check expiry date if provided
        if len(parts) >= 3:
            month = parts[1].strip()
            year = parts[2].strip()
            expiry_valid, expiry_msg = self.check_expiry_date(month, year)
            result['expiry_valid'] = expiry_valid
            result['expiry_message'] = expiry_msg
            result['expiry_date'] = f"{month.zfill(2)}/{year}"
            result['overall_valid'] = result['overall_valid'] and expiry_valid
        
        # Check CVV if provided
        if len(parts) >= 4:
            cvv = parts[3].strip()
            cvv_valid, cvv_msg = self.check_cvv_format(cvv, card_length)
            result['cvv_valid'] = cvv_valid
            result['cvv_message'] = cvv_msg
            result['cvv'] = cvv
            result['overall_valid'] = result['overall_valid'] and cvv_valid
        
        return result
    
    def check_card_with_api(self, card_input):
        """Check card using chkr.cc API for enhanced validation"""
        try:
            # Format: card|mm|yyyy|cvv
            api_url = "https://api.chkr.cc/"
            payload = {"data": card_input}
            
            response = requests.post(api_url, json=payload, timeout=10)
            
            if response.status_code == 200:
                # API returns JSON as string, need to parse it
                try:
                    result = response.json()
                    return result
                except:
                    # Try parsing as text first
                    text_response = response.text
                    result = json.loads(text_response)
                    return result
            else:
                return None
        except Exception as e:
            # Silently fail and return None (fallback to basic check)
            return None


# Initialize generator
vcc_gen = VCCGenerator()


class AddressGenerator:
    """Generate fake addresses"""
    
    def __init__(self):
        # Universal street names
        self.street_names = [
            "Main", "Oak", "Park", "Elm", "Maple", "Cedar", "Pine", "First", "Second", "Third",
            "Washington", "Lincoln", "Jefferson", "Madison", "Adams", "Jackson", "Monroe", "Wilson",
            "Broadway", "Church", "Market", "State", "Union", "High", "Spring", "Lake", "Hill",
            "River", "Forest", "Garden", "Valley", "Bridge", "Mill", "School", "College", "University",
            "King", "Queen", "Victoria", "Royal", "Central", "Grand", "New", "Old", "North", "South",
            "East", "West", "Green", "Blue", "Red", "White", "Black", "Golden", "Silver", "Sunset"
        ]
        
        self.street_types = [
            "Street", "Avenue", "Road", "Drive", "Lane", "Court", "Place", "Way", "Boulevard",
            "Circle", "Parkway", "Terrace", "Trail", "Square", "Plaza", "Commons", "Close",
            "Crescent", "Grove", "Heights", "Meadow", "Ridge", "View", "Walk", "Crossing"
        ]
        
        # Country-specific street names
        self.country_street_names = {
            "Bangladesh": [
                "Dhanmondi", "Gulshan", "Banani", "Uttara", "Mirpur", "Motijheel", "Farmgate",
                "Shahbagh", "Ramna", "Wari", "Old Dhaka", "Tejgaon", "Mohakhali", "Kakrail",
                "Malibagh", "Rampura", "Badda", "Khilgaon", "Shantinagar", "New Market"
            ],
            "India": [
                "MG Road", "Park Street", "Marine Drive", "Connaught Place", "Brigade Road",
                "Commercial Street", "Hauz Khas", "Koramangala", "Andheri", "Bandra", "Powai"
            ],
            "Pakistan": [
                "Shahrah-e-Faisal", "Mall Road", "I.I. Chundrigar Road", "Jinnah Avenue",
                "Ferozepur Road", "The Mall", "University Road", "G.T. Road"
            ]
        }
        
        self.cities = [
            "New York", "Los Angeles", "Chicago", "Houston", "Phoenix", "Philadelphia", "San Antonio",
            "San Diego", "Dallas", "San Jose", "Austin", "Jacksonville", "Fort Worth", "Columbus",
            "Charlotte", "San Francisco", "Indianapolis", "Seattle", "Denver", "Washington", "Boston",
            "El Paso", "Nashville", "Detroit", "Oklahoma City", "Portland", "Las Vegas", "Memphis",
            "Louisville", "Baltimore", "Milwaukee", "Albuquerque", "Tucson", "Fresno", "Sacramento",
            "Kansas City", "Mesa", "Atlanta", "Omaha", "Colorado Springs", "Raleigh", "Virginia Beach",
            "Miami", "Oakland", "Minneapolis", "Tulsa", "Cleveland", "Wichita", "Arlington"
        ]
        
        self.states = [
            "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut",
            "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa",
            "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan",
            "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
            "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio",
            "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota",
            "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia",
            "Wisconsin", "Wyoming"
        ]
        
        self.state_abbrev = {
            "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
            "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
            "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
            "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
            "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
            "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
            "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
            "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
            "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
            "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
            "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"
        }
        
        self.countries = [
            "United States", "Canada", "United Kingdom", "Australia", "Germany", "France", "Italy",
            "Spain", "Netherlands", "Belgium", "Switzerland", "Sweden", "Norway", "Denmark", "Finland",
            "Bangladesh", "India", "Pakistan", "Nepal", "Sri Lanka", "Thailand", "Malaysia", "Singapore",
            "Indonesia", "Philippines", "Vietnam", "Japan", "South Korea", "China", "Brazil", "Mexico"
        ]
        
        # Country-specific data
        self.country_data = {
            "Bangladesh": {
                "cities": [
                    # Major Cities (14)
                    "Dhaka", "Chittagong", "Sylhet", "Rajshahi", "Khulna", "Barisal", "Comilla",
                    "Rangpur", "Mymensingh", "Narayanganj", "Gazipur", "Savar", "Tongi", "Jessore",
                    # Popular Cities (10)
                    "Cox's Bazar", "Bogra", "Dinajpur", "Faridpur", "Kushtia", "Noakhali", "Pabna",
                    "Sirajganj", "Tangail", "Feni",
                    # Dhaka Division Cities (10)
                    "Jamalpur", "Sherpur", "Netrokona", "Kishoreganj", "Manikganj", "Munshiganj", "Narsingdi",
                    "Gopalganj", "Madaripur", "Shariatpur",
                    # Khulna Division Cities (7)
                    "Jhenaidah", "Magura", "Meherpur", "Chuadanga", "Jashore", "Satkhira", "Bagerhat",
                    # Barisal Division Cities (5)
                    "Pirojpur", "Jhalokati", "Bhola", "Patuakhali", "Barguna",
                    # Rangpur Division Cities (6)
                    "Lalmonirhat", "Nilphamari", "Panchagarh", "Thakurgaon", "Kurigram", "Gaibandha",
                    # Rajshahi Division Cities (5)
                    "Naogaon", "Natore", "Chapainawabganj", "Joypurhat", "Saidpur",
                    # Sylhet Division Cities (3)
                    "Habiganj", "Moulvibazar", "Sunamganj",
                    # Chittagong Division Cities (4)
                    "Bandarban", "Rangamati", "Khagrachhari", "Lakshmipur",
                    # Additional Important Cities (64 total unique cities)
                    "Chandpur", "Brahmanbaria", "Bhairab", "Ashuganj", "Akhaura", "Kasba", "Nabinagar",
                    "Bancharampur", "Sarail", "Palash", "Shibpur", "Raipura", "Belabo", "Monohardi",
                    "Dohar", "Keraniganj", "Dhamrai", "Nawabganj", "Sreepur", "Kapasia", "Kaliganj",
                    "Basail", "Ghatail", "Sakhipur", "Bhuapur", "Gopalpur", "Bhairab Bazar", "Bajitpur",
                    "Rajbari", "Kaliakair", "Kuliarchar", "Hossainpur", "Pakundia", "Katiadi", "Karimganj",
                    "Austagram", "Mithamain", "Nikli", "Itna", "Tarail", "Maijdee", "Sonagazi", "Chhagalnaiya",
                    "Fulgazi", "Parshuram", "Daganbhuiyan", "Sonaimuri", "Begumganj", "Chatkhil", "Senbagh",
                    "Kabirhat", "Subarnachar", "Hatiya", "Companiganj", "Basurhat", "Char Jabbar", "Char Fasson",
                    "Teknaf", "Ukhiya", "Ramu", "Chakaria", "Lohagara", "Satkania", "Banshkhali", "Boalkhali",
                    "Raujan", "Fatikchhari", "Hathazari", "Sandwip", "Sitakunda", "Mirsharai", "Anwara", "Chandanaish",
                    "Patiya", "Roujan", "Bhatiari", "Fouzdarhat", "Karnaphuli", "Panchlaish", "Chandgaon", "Bakalia"
                ],
                "divisions": ["Dhaka", "Chittagong", "Sylhet", "Rajshahi", "Khulna", "Barisal", "Rangpur", "Mymensingh"],
                "areas": {
                    "Dhaka": ["Dhanmondi", "Gulshan", "Banani", "Uttara", "Mirpur", "Motijheel", "Farmgate", "Shahbagh"],
                    "Chittagong": ["Agrabad", "Pahartali", "Halishahar", "Nasirabad", "Kotwali", "Double Mooring"],
                    "Sylhet": ["Zindabazar", "Kumarpara", "Bandar Bazar", "Subidbazar", "Amberkhana"]
                },
                "postal_format": lambda: f"{random.randint(1000, 9999)}",
                "street_suffixes": ["Road", "Street", "Lane", "Avenue", "Goli", "Gali"]
            },
            "India": {
                "cities": [
                    "Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Surat",
                    "Lucknow", "Kanpur", "Nagpur", "Indore", "Thane", "Bhopal", "Visakhapatnam", "Patna", "Vadodara", "Ghaziabad",
                    "Ludhiana", "Agra", "Nashik", "Faridabad", "Meerut", "Rajkot", "Varanasi", "Srinagar", "Amritsar", "Allahabad",
                    "Howrah", "Ranchi", "Jabalpur", "Gwalior", "Vijayawada", "Jodhpur", "Raipur", "Kota", "Guwahati", "Chandigarh"
                ],
                "states": ["Maharashtra", "Delhi", "Karnataka", "Telangana", "Tamil Nadu", "West Bengal", "Gujarat", "Rajasthan", "Uttar Pradesh", "Madhya Pradesh", "Bihar", "Andhra Pradesh", "Punjab", "Haryana", "Assam"],
                "postal_format": lambda: f"{random.randint(100000, 999999)}"
            },
            "Pakistan": {
                "cities": [
                    "Karachi", "Lahore", "Islamabad", "Faisalabad", "Rawalpindi", "Multan", "Peshawar", "Quetta",
                    "Gujranwala", "Sialkot", "Bahawalpur", "Sargodha", "Sukkur", "Larkana", "Sheikhupura", "Rahim Yar Khan",
                    "Gujrat", "Kasur", "Mardan", "Mingora", "Nawabshah", "Chiniot", "Kotri", "Khanpur", "Hafizabad", "Kohat",
                    "Jacobabad", "Shikarpur", "Muzaffargarh", "Khanewal", "Hasan Abdal", "Kamoke", "Sahiwal", "Okara", "Wah Cantonment", "Dera Ghazi Khan"
                ],
                "provinces": ["Sindh", "Punjab", "Khyber Pakhtunkhwa", "Balochistan", "Gilgit-Baltistan"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Nepal": {
                "cities": [
                    "Kathmandu", "Pokhara", "Lalitpur", "Bharatpur", "Biratnagar", "Birgunj",
                    "Dharan", "Butwal", "Hetauda", "Nepalgunj", "Itahari", "Janakpur", "Ghorahi", "Tulsipur",
                    "Kalaiya", "Jitpur", "Kirtipur", "Tansen", "Dhangadhi", "Birendranagar", "Gulariya", "Rajbiraj",
                    "Lahan", "Siddharthanagar", "Bhadrapur", "Damak", "Mechinagar", "Bhimdatta", "Tikapur", "Byas"
                ],
                "provinces": ["Bagmati", "Gandaki", "Lumbini", "Karnali", "Sudurpashchim", "Koshi", "Madhesh"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Sri Lanka": {
                "cities": [
                    "Colombo", "Kandy", "Galle", "Jaffna", "Negombo", "Anuradhapura",
                    "Dehiwala-Mount Lavinia", "Moratuwa", "Sri Jayawardenepura Kotte", "Kalmunai", "Vavuniya", "Gampaha",
                    "Batticaloa", "Matara", "Ratnapura", "Kurunegala", "Badulla", "Trincomalee", "Kalutara", "Matale",
                    "Chavakachcheri", "Point Pedro", "Valvettithurai", "Hambantota", "Ampara", "Polonnaruwa", "Kegalle", "Puttalam"
                ],
                "provinces": ["Western", "Central", "Southern", "Northern", "Eastern", "North Western", "North Central", "Uva", "Sabaragamuwa"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Thailand": {
                "cities": [
                    "Bangkok", "Chiang Mai", "Pattaya", "Phuket", "Hat Yai", "Udon Thani",
                    "Nakhon Ratchasima", "Chiang Rai", "Surat Thani", "Khon Kaen", "Rayong", "Phitsanulok",
                    "Nakhon Si Thammarat", "Ubon Ratchathani", "Hua Hin", "Kanchanaburi", "Ayutthaya", "Sukhothai",
                    "Lampang", "Trang", "Songkhla", "Chonburi", "Samut Prakan", "Nonthaburi", "Pathum Thani", "Samut Sakhon",
                    "Nakhon Pathom", "Ratchaburi", "Phetchaburi", "Prachuap Khiri Khan", "Chachoengsao", "Chon Buri"
                ],
                "provinces": ["Bangkok", "Chiang Mai", "Chonburi", "Phuket", "Songkhla", "Nakhon Ratchasima", "Khon Kaen", "Ubon Ratchathani", "Surat Thani", "Rayong"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Malaysia": {
                "cities": [
                    "Kuala Lumpur", "Penang", "Johor Bahru", "Malacca", "Ipoh", "Kuching",
                    "Petaling Jaya", "Shah Alam", "Klang", "Subang Jaya", "Kota Kinabalu", "Kuala Terengganu",
                    "Kuantan", "Seremban", "Alor Setar", "Kangar", "Kota Bharu", "Miri", "Sibu", "Sandakan",
                    "Tawau", "Lahad Datu", "Kota Tinggi", "Batu Pahat", "Muar", "Segamat", "Kuala Selangor", "Port Dickson",
                    "Melaka", "Nilai", "Cyberjaya", "Putrajaya", "Kajang", "Ampang", "Cheras", "Kepong"
                ],
                "states": ["Selangor", "Penang", "Johor", "Malacca", "Perak", "Sarawak", "Sabah", "Kedah", "Kelantan", "Terengganu", "Pahang", "Negeri Sembilan", "Perlis"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Singapore": {
                "cities": ["Singapore"],
                "regions": ["Central", "North", "South", "East", "West"],
                "postal_format": lambda: f"{random.randint(100000, 999999)}"
            },
            "Indonesia": {
                "cities": [
                    "Jakarta", "Surabaya", "Bandung", "Medan", "Semarang", "Makassar",
                    "Palembang", "Tangerang", "Depok", "Bekasi", "Padang", "Malang", "Yogyakarta", "Denpasar",
                    "Batam", "Pekanbaru", "Bandar Lampung", "Bogor", "Cimahi", "Surakarta", "Pontianak", "Manado",
                    "Balikpapan", "Jambi", "Cilegon", "Mataram", "Kupang", "Palu", "Ambon", "Samarinda",
                    "Banjarmasin", "Tasikmalaya", "Cirebon", "Sukabumi", "Kediri", "Blitar", "Madiun", "Pasuruan"
                ],
                "provinces": ["Jakarta", "West Java", "East Java", "North Sumatra", "Central Java", "South Sumatra", "Banten", "Bali", "West Sumatra", "Riau", "Lampung", "South Kalimantan", "East Kalimantan"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Philippines": {
                "cities": [
                    "Manila", "Quezon City", "Cebu", "Davao", "Caloocan", "Makati",
                    "Taguig", "Pasig", "Valenzuela", "Las Piñas", "Parañaque", "Muntinlupa", "Marikina", "Mandaue",
                    "Bacolod", "General Santos", "Iloilo City", "Cagayan de Oro", "Bacoor", "Dasmariñas", "Antipolo", "San Jose del Monte",
                    "Zamboanga City", "Pasay", "Tarlac City", "Cainta", "San Pedro", "Lipa", "Batangas City", "Iligan",
                    "Butuan", "Roxas", "Legazpi", "Naga", "Tagum", "Cotabato City", "Puerto Princesa", "Olongapo"
                ],
                "regions": ["Metro Manila", "Central Visayas", "Davao Region", "Calabarzon", "Western Visayas", "Central Luzon", "Northern Mindanao", "Zamboanga Peninsula", "Bicol Region", "Ilocos Region"],
                "postal_format": lambda: f"{random.randint(1000, 9999)}"
            },
            "Vietnam": {
                "cities": [
                    "Ho Chi Minh City", "Hanoi", "Da Nang", "Hai Phong", "Can Tho",
                    "An Giang", "Bac Lieu", "Bac Ninh", "Ben Tre", "Binh Dinh", "Binh Duong", "Binh Phuoc", "Binh Thuan",
                    "Ca Mau", "Cao Bang", "Dak Lak", "Dak Nong", "Dien Bien", "Dong Nai", "Dong Thap", "Gia Lai",
                    "Ha Giang", "Ha Nam", "Ha Tinh", "Hai Duong", "Hau Giang", "Hoa Binh", "Hung Yen", "Khanh Hoa",
                    "Kien Giang", "Kon Tum", "Lai Chau", "Lam Dong", "Lang Son", "Lao Cai", "Long An", "Nam Dinh"
                ],
                "provinces": ["Ho Chi Minh", "Hanoi", "Da Nang", "Hai Phong", "Can Tho", "An Giang", "Binh Duong", "Dong Nai", "Khanh Hoa", "Lam Dong"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "Japan": {
                "cities": [
                    "Tokyo", "Osaka", "Yokohama", "Nagoya", "Sapporo", "Fukuoka",
                    "Kobe", "Kyoto", "Saitama", "Hiroshima", "Sendai", "Chiba", "Kitakyushu", "Sakai",
                    "Niigata", "Hamamatsu", "Kumamoto", "Sagamihara", "Shizuoka", "Okayama", "Kagoshima", "Hachioji",
                    "Funabashi", "Kawaguchi", "Himeji", "Utsunomiya", "Matsuyama", "Matsudo", "Nishinomiya", "Kawagoe",
                    "Kanazawa", "Oita", "Fukuyama", "Amagasaki", "Kurashiki", "Yokosuka", "Nagasaki", "Gifu"
                ],
                "prefectures": ["Tokyo", "Osaka", "Kanagawa", "Aichi", "Hokkaido", "Fukuoka", "Hyogo", "Kyoto", "Saitama", "Hiroshima", "Miyagi", "Chiba", "Shizuoka", "Okayama"],
                "postal_format": lambda: f"{random.randint(100, 999)}-{random.randint(1000, 9999)}"
            },
            "South Korea": {
                "cities": [
                    "Seoul", "Busan", "Incheon", "Daegu", "Daejeon", "Gwangju",
                    "Ulsan", "Suwon", "Changwon", "Goyang", "Yongin", "Seongnam", "Bucheon", "Ansan",
                    "Anyang", "Jeonju", "Cheonan", "Namyangju", "Hwaseong", "Cheongju", "Pohang", "Jinju",
                    "Gimhae", "Jeju", "Gunsan", "Iksan", "Mokpo", "Suncheon", "Yeosu", "Gangneung",
                    "Chuncheon", "Wonju", "Asan", "Icheon", "Gwangmyeong", "Pyeongtaek", "Siheung", "Gimpo"
                ],
                "provinces": ["Seoul", "Busan", "Incheon", "Gyeonggi", "Gyeongsang", "Jeolla", "Chungcheong", "Gangwon", "Jeju"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            },
            "China": {
                "cities": [
                    "Beijing", "Shanghai", "Guangzhou", "Shenzhen", "Chengdu", "Hangzhou",
                    "Chongqing", "Wuhan", "Xi'an", "Tianjin", "Nanjing", "Shenyang", "Qingdao", "Dalian",
                    "Dongguan", "Foshan", "Jinan", "Zhengzhou", "Changsha", "Kunming", "Harbin", "Changchun",
                    "Shijiazhuang", "Taiyuan", "Nanchang", "Hefei", "Fuzhou", "Xiamen", "Ningbo", "Wenzhou",
                    "Suzhou", "Wuxi", "Changzhou", "Zhongshan", "Zhuhai", "Shantou", "Jiangmen", "Huizhou"
                ],
                "provinces": ["Beijing", "Shanghai", "Guangdong", "Sichuan", "Zhejiang", "Jiangsu", "Shandong", "Henan", "Hubei", "Hunan", "Fujian", "Anhui", "Liaoning", "Jilin"],
                "postal_format": lambda: f"{random.randint(100000, 999999)}"
            },
            "Brazil": {
                "cities": [
                    "São Paulo", "Rio de Janeiro", "Brasília", "Salvador", "Fortaleza", "Belo Horizonte",
                    "Manaus", "Curitiba", "Recife", "Porto Alegre", "Belém", "Goiânia", "Guarulhos", "Campinas",
                    "São Luís", "São Gonçalo", "Maceió", "Duque de Caxias", "Natal", "Teresina", "Campo Grande", "Nova Iguaçu",
                    "São Bernardo do Campo", "João Pessoa", "Santo André", "Osasco", "Jaboatão dos Guararapes", "Ribeirão Preto", "Uberlândia", "Contagem",
                    "Aracaju", "Feira de Santana", "Cuiabá", "Joinville", "Aparecida de Goiânia", "Londrina", "Juiz de Fora", "Ananindeua"
                ],
                "states": ["São Paulo", "Rio de Janeiro", "Distrito Federal", "Bahia", "Ceará", "Minas Gerais", "Paraná", "Rio Grande do Sul", "Pernambuco", "Pará", "Goiás", "Amazonas", "Maranhão", "Alagoas"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}-{random.randint(100, 999)}"
            },
            "Mexico": {
                "cities": [
                    "Mexico City", "Guadalajara", "Monterrey", "Puebla", "Tijuana", "León",
                    "Juárez", "Torreón", "Querétaro", "San Luis Potosí", "Mérida", "Mexicali", "Aguascalientes", "Tlalnepantla",
                    "Chihuahua", "Saltillo", "Mazatlán", "Hermosillo", "Culiacán", "Reynosa", "Cancún", "Acapulco",
                    "Morelia", "Toluca", "Chimalhuacán", "Naucalpan", "Tlaquepaque", "Durango", "Tuxtla Gutiérrez", "Veracruz",
                    "Xalapa", "Oaxaca", "Campeche", "Villahermosa", "Chetumal", "Colima", "Zacatecas", "Tepic"
                ],
                "states": ["Mexico City", "Jalisco", "Nuevo León", "Puebla", "Baja California", "Guanajuato", "Chihuahua", "Yucatán", "Querétaro", "San Luis Potosí", "Quintana Roo", "Sonora", "Sinaloa", "Michoacán"],
                "postal_format": lambda: f"{random.randint(10000, 99999)}"
            }
        }
    
    def rand(self, min_val, max_val):
        """Generate random number"""
        if min_val == 0:
            return random.randint(0, max_val - 1)
        return random.randint(min_val, max_val)
    
    def generate_street_number(self):
        """Generate random street number"""
        return str(self.rand(1, 9999))
    
    def generate_street_address(self, country="United States"):
        """Generate random street address"""
        street_num = self.generate_street_number()
        
        # Use country-specific street names if available
        if country in self.country_street_names:
            street_name = random.choice(self.country_street_names[country])
            if country == "Bangladesh" and country in self.country_data and "street_suffixes" in self.country_data[country]:
                street_type = random.choice(self.country_data[country]["street_suffixes"])
            else:
                street_type = random.choice(self.street_types)
        else:
            street_name = random.choice(self.street_names)
            street_type = random.choice(self.street_types)
        
        # Format based on country
        if country == "Bangladesh":
            # Sometimes add house/flat number
            if random.random() < 0.4:  # 40% chance
                house_types = ["House", "Flat", "Apartment", "Building"]
                house_num = str(self.rand(1, 50))
                return f"House {house_num}, {street_num} {street_name} {street_type}"
            return f"{street_num} {street_name} {street_type}"
        elif country in ["India", "Pakistan"]:
            if random.random() < 0.3:
                apt_types = ["Flat", "Apartment", "Unit"]
                apt_num = str(self.rand(1, 999))
                return f"{street_num} {street_name} {street_type}, {random.choice(apt_types)} {apt_num}"
            return f"{street_num} {street_name} {street_type}"
        else:
            # Standard format
            if random.random() < 0.3:  # 30% chance
                apt_types = ["Apt", "Unit", "Suite", "#", "Apartment", "Flat"]
                apt_num = str(self.rand(1, 999))
                return f"{street_num} {street_name} {street_type}, {random.choice(apt_types)} {apt_num}"
            return f"{street_num} {street_name} {street_type}"
    
    def generate_city(self, country="United States"):
        """Generate random city"""
        if country in self.country_data and "cities" in self.country_data[country]:
            return random.choice(self.country_data[country]["cities"])
        return random.choice(self.cities)
    
    def generate_state(self, abbrev=False, country="United States"):
        """Generate random state/province"""
        if country in self.country_data:
            country_info = self.country_data[country]
            if "states" in country_info:
                return random.choice(country_info["states"])
            elif "provinces" in country_info:
                return random.choice(country_info["provinces"])
            elif "divisions" in country_info:
                return random.choice(country_info["divisions"])
            elif "regions" in country_info:
                return random.choice(country_info["regions"])
            elif "prefectures" in country_info:
                return random.choice(country_info["prefectures"])
        
        state = random.choice(self.states)
        if abbrev:
            return self.state_abbrev[state]
        return state
    
    def generate_zip_code(self, country="United States"):
        """Generate random ZIP/postal code"""
        if country in self.country_data and "postal_format" in self.country_data[country]:
            return self.country_data[country]["postal_format"]()
        return f"{self.rand(10000, 99999)}"
    
    def generate_phone(self, country_code="+1"):
        """Generate random phone number"""
        area_code = self.rand(200, 999)
        exchange = self.rand(200, 999)
        number = self.rand(1000, 9999)
        return f"{country_code} ({area_code}) {exchange}-{number}"
    
    def generate_email(self, first_name=None, last_name=None):
        """Generate random email"""
        domains = [
            "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com",
            "icloud.com", "mail.com", "protonmail.com", "yandex.com", "zoho.com"
        ]
        
        if first_name and last_name:
            formats = [
                f"{first_name.lower()}.{last_name.lower()}",
                f"{first_name.lower()}{last_name.lower()}",
                f"{first_name.lower()}{self.rand(1, 999)}",
                f"{last_name.lower()}{self.rand(1, 999)}"
            ]
            username = random.choice(formats)
        else:
            usernames = [
                f"user{self.rand(1000, 9999)}",
                f"person{self.rand(100, 999)}",
                f"test{self.rand(100, 999)}",
                f"demo{self.rand(100, 999)}"
            ]
            username = random.choice(usernames)
        
        return f"{username}@{random.choice(domains)}"
    
    def generate_full_address(self, include_phone=False, include_email=False, country=None, include_area=False):
        """Generate complete fake address"""
        # Select random country if not specified
        if country is None:
            country = random.choice(self.countries)
        
        street = self.generate_street_address(country)
        city = self.generate_city(country)
        state = self.generate_state(abbrev=False, country=country)
        zip_code = self.generate_zip_code(country)
        
        # Add area/neighborhood for some countries
        area_text = ""
        if include_area and country in self.country_data:
            country_info = self.country_data[country]
            if "areas" in country_info and city in country_info["areas"]:
                area = random.choice(country_info["areas"][city])
                area_text = f", {area}"
        
        # Format address based on country
        if country == "United States":
            state_abbrev = self.state_abbrev.get(state, state[:2].upper())
            address = f"{street}\n{city}{area_text}, {state_abbrev} {zip_code}\n{country}"
        elif country == "Bangladesh":
            if area_text:
                address = f"{street}\n{area_text[2:]}, {city}\n{state}, {country} - {zip_code}"
            else:
                address = f"{street}\n{city}, {state}\n{country} - {zip_code}"
        elif country == "India":
            address = f"{street}\n{city}{area_text}, {state} {zip_code}\n{country}"
        elif country == "Pakistan":
            address = f"{street}\n{city}{area_text}, {state} {zip_code}\n{country}"
        elif country == "Japan":
            address = f"{street}\n{city}, {state} {zip_code}\n{country}"
        elif country == "Brazil":
            address = f"{street}\n{city} - {state}\n{zip_code} - {country}"
        elif country == "United Kingdom":
            address = f"{street}\n{city}{area_text}\n{state} {zip_code}\n{country}"
        else:
            address = f"{street}\n{city}{area_text}, {state} {zip_code}\n{country}"
        
        result = {
            'street': street,
            'city': city,
            'state': state,
            'zip': zip_code,
            'country': country,
            'full_address': address
        }
        
        if include_phone:
            # Country code based on country
            country_codes = {
                "Bangladesh": "+880", "India": "+91", "Pakistan": "+92", "Nepal": "+977",
                "Sri Lanka": "+94", "Thailand": "+66", "Malaysia": "+60", "Singapore": "+65",
                "Indonesia": "+62", "Philippines": "+63", "Vietnam": "+84", "Japan": "+81",
                "South Korea": "+82", "China": "+86", "Brazil": "+55", "Mexico": "+52"
            }
            code = country_codes.get(country, "+1")
            result['phone'] = self.generate_phone(country_code=code)
        
        if include_email:
            result['email'] = self.generate_email()
        
        return result


# Initialize address generator
address_gen = AddressGenerator()


def get_main_keyboard():
    """Create main keyboard with premium buttons"""
    keyboard = [
        [
            KeyboardButton("✨ Custom Generate"),
            KeyboardButton("🔍 Check Card")
        ],
        [
            KeyboardButton("💎 Find BIN"),
            KeyboardButton("📍 Generate Address")
        ],
        [
            KeyboardButton("📧 Temp Mail"),
            KeyboardButton("📊 Card Info")
        ],
        [
            KeyboardButton("❓ Help"),
            KeyboardButton("ℹ️ About")
        ]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)


def is_admin(user_id):
    """Check if user is admin"""
    return user_id in ADMIN_IDS


def get_user_daily_attempts(user_id):
    """Get user's daily generation attempt count"""
    today = datetime.now().strftime('%Y-%m-%d')
    key = f"{user_id}_{today}"
    return bot_stats['user_daily_attempts'].get(key, 0)

def get_daily_limit():
    """Get current daily generation limit"""
    return bot_config.get('daily_generation_limit', 5)

def can_generate_cards(user_id, quantity=1):
    """Check if user can generate cards (limit: configurable attempts per day, max 1000 cards per attempt for users)"""
    # Check quantity limit for non-admins (max 1000 cards per generation)
    if not is_admin(user_id):
        if quantity > 1000:
            return False, f"❌ Maximum limit is 1000 cards per generation! You requested {quantity} cards. Please generate 1000 or fewer cards at once."
    
    if is_admin(user_id):
        return True, None  # Admins have no limit
    
    today = datetime.now().strftime('%Y-%m-%d')
    key = f"{user_id}_{today}"
    current_attempts = bot_stats['user_daily_attempts'].get(key, 0)
    max_attempts = bot_config.get('daily_generation_limit', 5)
    
    if current_attempts >= max_attempts:
        return False, f"Daily generation limit reached! You have used {current_attempts}/{max_attempts} attempts today. Limit resets tomorrow."
    
    return True, None

def update_user_generation_attempt(user_id):
    """Update user's daily generation attempt count"""
    today = datetime.now().strftime('%Y-%m-%d')
    key = f"{user_id}_{today}"
    bot_stats['user_daily_attempts'][key] = bot_stats['user_daily_attempts'].get(key, 0) + 1
    # Save stats immediately after updating attempts to ensure persistence
    save_stats()

def split_long_message(text, max_length=4000):
    """Split long message into multiple messages if it exceeds Telegram's limit"""
    if len(text) <= max_length:
        return [text]
    
    messages = []
    current_message = ""
    
    # Split by lines to avoid breaking in the middle of a card
    lines = text.split('\n')
    
    for line in lines:
        # If adding this line would exceed limit, save current and start new
        if len(current_message) + len(line) + 1 > max_length:
            if current_message:
                messages.append(current_message)
            current_message = line
        else:
            if current_message:
                current_message += '\n' + line
            else:
                current_message = line
    
    if current_message:
        messages.append(current_message)
    
    return messages

def update_stats(user_id, command=None, action=None):
    """Update bot statistics"""
    bot_stats['total_users'].add(user_id)
    today = datetime.now().strftime('%Y-%m-%d')
    bot_stats['users_by_date'][today] += 1
    
    if command:
        bot_stats['total_commands'] += 1
        bot_stats['commands_count'][command] += 1
    
    if action == 'generate':
        bot_stats['cards_generated'] += 1
    elif action == 'check':
        bot_stats['cards_checked'] += 1
    elif action == 'address':
        bot_stats['addresses_generated'] += 1
    
    # Auto-save stats periodically (every 5 updates to reduce file I/O)
    if bot_stats['total_commands'] % 5 == 0:
        save_stats()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a message when the command /start is issued."""
    user_id = update.effective_user.id
    update_stats(user_id, command='start')
    
    welcome_message = """
🤖 *Welcome to VCC Generator Bot!*

This bot can generate Virtual Credit Cards (VCC) for testing purposes.

*Commands:*
/start - Show this message
/generate - Generate credit cards
/check - Check credit card validity
/address - Generate fake address
/help - Show help

*How to use:*
1. Send a BIN (Bank Identification Number) - at least 6 digits
2. You can use 'x' for random digits (e.g., 411111xxxxxx)
3. The bot will generate valid credit card numbers

*Example:*
Send: `411111xxxxxx` or `411111000000000`

⚠️ *Note:* These are for testing purposes only!
    """
    keyboard = get_main_keyboard()
    await update.message.reply_text(
        welcome_message, 
        parse_mode='Markdown',
        reply_markup=keyboard
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send help message"""
    help_text = """
*VCC Generator Bot Help*

*Commands:*
/start - Start the bot
/generate - Generate cards with options
/check - Check credit card validity
/address - Generate fake address
/help - Show this help

*Usage:*
1. Send a BIN number (6+ digits)
   Example: `411111xxxxxx` or `411111000000000`

2. Or use /generate command for interactive generation

*BIN Examples:*
- Visa: `411111xxxxxx` or `4xxxxxxxxxxxxxxx`
- Mastercard: `555555xxxxxx` or `5xxxxxxxxxxxxxxx`
- Amex: `378282xxxxxx` or `3xxxxxxxxxxxxxx`

*Features:*
✅ Generate valid credit cards
✅ Check card validity (Luhn algorithm)
✅ Validate expiry dates
✅ Validate CVV format
✅ Auto-detect card type
✅ Generate expiry date
✅ Generate CVV
✅ Multiple cards at once
✅ Generate fake addresses
✅ Generate phone numbers
✅ Generate email addresses

⚠️ *Disclaimer:* Generated cards are for testing/educational purposes only!
    """
    keyboard = get_main_keyboard()
    await update.message.reply_text(
        help_text, 
        parse_mode='Markdown',
        reply_markup=keyboard
    )


async def generate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Interactive card generation"""
    user_id = update.effective_user.id
    update_stats(user_id, command='generate')
    
    keyboard = [
        [InlineKeyboardButton("Generate 1 Card", callback_data="gen_1")],
        [InlineKeyboardButton("Generate 5 Cards", callback_data="gen_5")],
        [InlineKeyboardButton("Generate 10 Cards", callback_data="gen_10")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "Please send me a BIN number (6+ digits) first, then use the buttons below to generate cards.\n\n"
        "Example: `411111xxxxxx`",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


async def address_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Generate fake address command"""
    user_id = update.effective_user.id
    update_stats(user_id, command='address')
    
    keyboard_address = [
        [
            InlineKeyboardButton("📍 Random Country", callback_data="addr_basic"),
            InlineKeyboardButton("🇧🇩 Bangladesh", callback_data="addr_country_Bangladesh")
        ],
        [
            InlineKeyboardButton("🇮🇳 India", callback_data="addr_country_India"),
            InlineKeyboardButton("🇵🇰 Pakistan", callback_data="addr_country_Pakistan")
        ],
        [
            InlineKeyboardButton("🌍 More Countries", callback_data="addr_countries")
        ],
        [
            InlineKeyboardButton("📞 With Phone", callback_data="addr_phone"),
            InlineKeyboardButton("📋 Full Details", callback_data="addr_full")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard_address)
    
    await update.message.reply_text(
        "📍 *Address Generator*\n\n"
        "Choose a country or option:",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin panel command"""
    user_id = update.effective_user.id
    
    if not is_admin(user_id):
        await update.message.reply_text("❌ Access denied. You are not an admin.")
        return
    
    keyboard = [
        [
            InlineKeyboardButton("📊 Statistics", callback_data="admin_stats"),
            InlineKeyboardButton("👥 Users", callback_data="admin_users")
        ],
        [
            InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
            InlineKeyboardButton("📝 Commands", callback_data="admin_commands")
        ],
        [
            InlineKeyboardButton("🔄 Refresh Stats", callback_data="admin_refresh"),
            InlineKeyboardButton("⚙️ Settings", callback_data="admin_settings")
        ],
        [
            InlineKeyboardButton("📋 Export Data", callback_data="admin_export"),
            InlineKeyboardButton("🗑️ Clear Stats", callback_data="admin_clear")
        ],
        [
            InlineKeyboardButton("💳 Manage BINs", callback_data="admin_bins"),
            InlineKeyboardButton("⚙️ Generation Limit", callback_data="admin_limit")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    uptime = datetime.now() - bot_stats['start_time']
    days = uptime.days
    hours, remainder = divmod(uptime.seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    
    admin_text = f"""🔐 *Admin Panel*

*Bot Status:* ✅ Online
*Uptime:* {days}d {hours}h {minutes}m
*Total Users:* {len(bot_stats['total_users'])}
*Total Commands:* {bot_stats['total_commands']}

*Quick Stats:*
• Cards Generated: {bot_stats['cards_generated']}
• Cards Checked: {bot_stats['cards_checked']}
• Addresses Generated: {bot_stats['addresses_generated']}

Choose an option:"""
    
    await update.message.reply_text(
        admin_text,
        parse_mode='Markdown',
        reply_markup=reply_markup
    )


async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check credit card command"""
    user_id = update.effective_user.id
    update_stats(user_id, command='check')
    
    help_text = """
🔍 *Premium CC Checker*

Send me a credit card to check its validity:

*Supported Formats:*
1️⃣ Single card
   `4111111111111111|12|2025|123`

2️⃣ Multiple cards (one per line)
   `4111111111111111|12|2025|123
   5555555555554444|06|2026|456
   378282246310005|12|2025|1234`

*Validation Features:*
✅ Luhn algorithm validation
✅ Card type detection (Visa, Mastercard, Amex, Discover)
✅ Expiry date validation
✅ CVV format validation
✅ Card length verification
✅ BIN analysis

*Examples:*
• `4111111111111111`
• `4111111111111111|12|2025`
• `4111111111111111|12|2025|123`

💡 *Tip:* You can check unlimited cards by sending multiple cards (one per line)!
    """
    
    # Add inline keyboard for quick actions
    keyboard_inline = [
        [
            InlineKeyboardButton("📝 Check Format Help", callback_data="check_help_format"),
            InlineKeyboardButton("❓ What is Luhn?", callback_data="check_help_luhn")
        ],
        [
            InlineKeyboardButton("🔄 Generate Test Card", callback_data="check_generate_test"),
            InlineKeyboardButton("📦 Batch Check", callback_data="check_batch_mode")
        ]
    ]
    inline_markup = InlineKeyboardMarkup(keyboard_inline)
    
    keyboard = get_main_keyboard()
    await update.message.reply_text(
        help_text, 
        parse_mode='Markdown',
        reply_markup=inline_markup
    )
    
    # Also send the main keyboard
    await update.message.reply_text(
        "👇 Use buttons below for other features:",
        reply_markup=keyboard
    )




async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages"""
    user_id = update.effective_user.id
    text = update.message.text.strip()
    keyboard = get_main_keyboard()
    
    # Check if admin is broadcasting
    if is_admin(user_id) and context.user_data.get(f'admin_broadcast_{user_id}'):
        if text.lower() == '/cancel':
            context.user_data[f'admin_broadcast_{user_id}'] = False
            await update.message.reply_text("❌ Broadcast cancelled.")
            return
        
        # Broadcast message to all users
        users = list(bot_stats['total_users'])
        total = len(users)
        sent = 0
        failed = 0
        
        await update.message.reply_text(f"📢 Broadcasting to {total} users...")
        
        for uid in users:
            try:
                await context.bot.send_message(chat_id=uid, text=text)
                sent += 1
            except Exception as e:
                failed += 1
                logger.error(f"Failed to send broadcast to {uid}: {str(e)}")
        
        context.user_data[f'admin_broadcast_{user_id}'] = False
        await update.message.reply_text(
            f"✅ *Broadcast Complete*\n\n"
            f"• Total: {total}\n"
            f"• Sent: {sent}\n"
            f"• Failed: {failed}",
            parse_mode='Markdown'
        )
        return
    
    # Check if admin is setting generation limit
    if is_admin(user_id) and context.user_data.get(f'admin_limit_set_{user_id}'):
        if text.lower() == '/cancel':
            context.user_data[f'admin_limit_set_{user_id}'] = False
            await update.message.reply_text("❌ Limit setting cancelled.")
            return
        
        try:
            new_limit = int(text.strip())
            if new_limit < 1:
                await update.message.reply_text("❌ Limit must be at least 1.")
                return
            if new_limit > 100:
                await update.message.reply_text("❌ Limit cannot exceed 100.")
                return
            
            bot_config['daily_generation_limit'] = new_limit
            save_config()
            context.user_data[f'admin_limit_set_{user_id}'] = False
            
            await update.message.reply_text(
                f"✅ *Generation Limit Updated!*\n\n"
                f"*New Limit:* {new_limit} attempts per user per day\n\n"
                f"This change will apply to all users immediately.",
                parse_mode='Markdown'
            )
        except ValueError:
            await update.message.reply_text("❌ Invalid number. Please send a valid number (1-100).")
        return
    
    # Check if admin is adding BIN
    if is_admin(user_id) and context.user_data.get(f'admin_bin_add_{user_id}'):
        if text.lower() == '/cancel':
            context.user_data[f'admin_bin_add_{user_id}'] = False
            context.user_data[f'admin_bin_type_{user_id}'] = None
            context.user_data[f'admin_bin_step_{user_id}'] = None
            context.user_data[f'admin_bin_number_{user_id}'] = None
            await update.message.reply_text("❌ BIN addition cancelled.")
            return
        
        step = context.user_data.get(f'admin_bin_step_{user_id}', 'bin')
        card_type = context.user_data.get(f'admin_bin_type_{user_id}')
        
        if step == 'bin':
            # Step 1: Get BIN number - support any length (6 or more)
            bin_text = re.sub(r'[^0-9xX]', '', text.replace(' ', '').upper())
            if len(bin_text) < 6:
                await update.message.reply_text("❌ Invalid BIN. Please send at least 6 digits.")
                return
            
            # Use full BIN (not just first 6 digits) - support any length
            bin_number = bin_text
            
            if not card_type or card_type not in common_bins:
                await update.message.reply_text("❌ Invalid card type. Please try again.")
                context.user_data[f'admin_bin_add_{user_id}'] = False
                return
            
            # Check if BIN already exists - compare first 6 digits for uniqueness
            bin_check = bin_number[:6]  # Use first 6 for duplicate check
            existing_bins = [b[0][:6] for b in common_bins[card_type]]
            if bin_check in existing_bins:
                await update.message.reply_text(f"❌ BIN starting with `{bin_check}` already exists for {card_type}.")
                return
            
            # Store BIN and move to description step
            context.user_data[f'admin_bin_number_{user_id}'] = bin_text
            context.user_data[f'admin_bin_step_{user_id}'] = 'description'
            
            await update.message.reply_text(
                f"✅ *BIN Received: `{bin_number}`*\n\n"
                f"Step 2/2: Now send me the description/text for this BIN.\n\n"
                f"Example: `Premium Card`, `Business Card`, `Test Card`, etc.\n\n"
                f"Type /cancel to cancel.",
                parse_mode='Markdown'
            )
        
        elif step == 'description':
            # Step 2: Get description
            description = text.strip()
            if not description:
                await update.message.reply_text("❌ Description cannot be empty. Please send a description.")
                return
            
            bin_text = context.user_data.get(f'admin_bin_number_{user_id}')
            if not bin_text:
                await update.message.reply_text("❌ Error: BIN not found. Please start over.")
                context.user_data[f'admin_bin_add_{user_id}'] = False
                return
            
            # Add BIN with custom description
            common_bins[card_type].append((bin_text, description))
            save_bins()  # Save to file
            
            # Clear all related data
            context.user_data[f'admin_bin_add_{user_id}'] = False
            context.user_data[f'admin_bin_type_{user_id}'] = None
            context.user_data[f'admin_bin_step_{user_id}'] = None
            bin_number = bin_text[:6]
            context.user_data[f'admin_bin_number_{user_id}'] = None
            
            await update.message.reply_text(
                f"✅ *BIN Added Successfully!*\n\n"
                f"*Card Type:* {card_type.upper()}\n"
                f"*BIN:* `{bin_number}`\n"
                f"*Description:* {description}\n\n"
                f"Users can now use this BIN in the BIN Finder.",
                parse_mode='Markdown'
            )
        return
    
    # Check if admin is editing BIN
    if is_admin(user_id) and context.user_data.get(f'admin_bin_editing_{user_id}'):
        if text.lower() == '/cancel':
            context.user_data[f'admin_bin_editing_{user_id}'] = False
            context.user_data[f'admin_bin_edit_type_{user_id}'] = None
            context.user_data[f'admin_bin_edit_index_{user_id}'] = None
            context.user_data[f'admin_bin_edit_field_{user_id}'] = None
            await update.message.reply_text("❌ BIN editing cancelled.")
            return
        
        card_type = context.user_data.get(f'admin_bin_edit_type_{user_id}')
        index = context.user_data.get(f'admin_bin_edit_index_{user_id}')
        field = context.user_data.get(f'admin_bin_edit_field_{user_id}')
        
        if not card_type or index is None or not field:
            await update.message.reply_text("❌ Error: Edit session expired. Please try again.")
            context.user_data[f'admin_bin_editing_{user_id}'] = False
            return
        
        if card_type not in common_bins or index >= len(common_bins[card_type]):
            await update.message.reply_text("❌ Error: BIN not found. Please try again.")
            context.user_data[f'admin_bin_editing_{user_id}'] = False
            return
        
        if field == 'bin':
            # Edit BIN number - support any length (6 or more)
            bin_text = re.sub(r'[^0-9xX]', '', text.replace(' ', '').upper())
            if len(bin_text) < 6:
                await update.message.reply_text("❌ Invalid BIN. Please send at least 6 digits.")
                return
            
            # Check if new BIN already exists (except current one) - compare first 6 digits for uniqueness
            bin_number = bin_text  # Store full BIN
            bin_check = bin_text[:6]  # Use first 6 for duplicate check
            existing_bins = [b[0][:6] for i, b in enumerate(common_bins[card_type]) if i != index]
            if bin_check in existing_bins:
                await update.message.reply_text(f"❌ BIN starting with `{bin_check}` already exists for {card_type}.")
                return
            
            # Update BIN
            old_bin, desc = common_bins[card_type][index]
            common_bins[card_type][index] = (bin_text, desc)
            save_bins()  # Save to file
            
            context.user_data[f'admin_bin_editing_{user_id}'] = False
            context.user_data[f'admin_bin_edit_type_{user_id}'] = None
            context.user_data[f'admin_bin_edit_index_{user_id}'] = None
            context.user_data[f'admin_bin_edit_field_{user_id}'] = None
            
            # Display first 10 digits for long BINs
            old_display = old_bin[:10] if len(old_bin) > 10 else old_bin
            new_display = bin_number[:10] if len(bin_number) > 10 else bin_number
            await update.message.reply_text(
                f"✅ *BIN Number Updated!*\n\n"
                f"*Card Type:* {card_type.upper()}\n"
                f"*Old BIN:* `{old_display}`\n"
                f"*New BIN:* `{new_display}`\n"
                f"*Description:* {desc}",
                parse_mode='Markdown'
            )
        
        elif field == 'description':
            # Edit description
            new_desc = text.strip()
            if not new_desc:
                await update.message.reply_text("❌ Description cannot be empty. Please send a description.")
                return
            
            # Update description
            bin_num, old_desc = common_bins[card_type][index]
            common_bins[card_type][index] = (bin_num, new_desc)
            save_bins()  # Save to file
            
            context.user_data[f'admin_bin_editing_{user_id}'] = False
            context.user_data[f'admin_bin_edit_type_{user_id}'] = None
            context.user_data[f'admin_bin_edit_index_{user_id}'] = None
            context.user_data[f'admin_bin_edit_field_{user_id}'] = None
            
            display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
            
            await update.message.reply_text(
                f"✅ *Description Updated!*\n\n"
                f"*Card Type:* {card_type.upper()}\n"
                f"*BIN:* `{display_bin}`\n"
                f"*Old Description:* {old_desc}\n"
                f"*New Description:* {new_desc}",
                parse_mode='Markdown'
            )
        return
    
    # Handle keyboard button clicks
    if text == "🔍 Check Card":
        await check_command(update, context)
        return
    elif text == "❓ Help" or text == "📋 Help":
        await help_command(update, context)
        return
    elif text == "💎 Find BIN" or text == "🔍 Find BIN":
        # BIN Finder
        bin_finder_text = """🔍 *BIN Finder*

Choose a card type to see common BINs:

*What is a BIN?*
BIN (Bank Identification Number) is the first 6 digits of a credit card that identify the bank and card type.

*How to use:*
1. Select a card type below
2. Choose a BIN from the list
3. Use it to generate cards!"""
        
        keyboard_bin = [
            [
                InlineKeyboardButton("💳 Visa", callback_data="bin_visa"),
                InlineKeyboardButton("💳 Mastercard", callback_data="bin_mastercard")
            ],
            [
                InlineKeyboardButton("💳 Amex", callback_data="bin_amex"),
                InlineKeyboardButton("💳 Discover", callback_data="bin_discover")
            ],
            [
                InlineKeyboardButton("🌍 All BINs", callback_data="bin_all")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard_bin)
        
        await update.message.reply_text(
            bin_finder_text,
            parse_mode='Markdown',
            reply_markup=reply_markup
        )
        return
    elif text == "📧 Temp Mail":
        temp_mail_message = """📧 Temp Mail Service

আমাদের dedicated Temp Mail bot ব্যবহার করুন!

🤖 Bot: @tempmailrl_bot

✨ Features:
• Generate temporary emails
• Check inbox
• Receive messages
• Fast & reliable

👉 Click the bot link above to start using temp mail service!"""
        await update.message.reply_text(
            temp_mail_message,
            reply_markup=keyboard
        )
        return
    elif text == "ℹ️ About":
        about_text = """
ℹ️ *About VCC Generator Bot*

*Version:* 1.3
*Developer:* VISATK

*Features:*
✅ Generate valid credit cards
✅ Check card validity
✅ Luhn algorithm validation
✅ Card type detection
✅ Expiry & CVV validation

*Open Source Project*

⚠️ *Disclaimer:*
This bot is for educational and testing purposes only. Generated cards are not real and cannot be used for actual transactions.
        """
        await update.message.reply_text(
            about_text,
            parse_mode='Markdown',
            reply_markup=keyboard
        )
        return
    elif text == "✨ Custom Generate" or text == "⚙️ Custom Generate":
        # Custom card generation with user's own BIN and quantity
        context.user_data['custom_generate'] = True
        context.user_data['custom_generate_step'] = 'bin'  # Step: bin or quantity
        await update.message.reply_text(
            "✨ *Custom Card Generation*\n\n"
            "Step 1/2: Send me your BIN number (6+ digits).\n\n"
            "*Format:*\n"
            "• BIN only: `453201`\n"
            "• With x: `453201xxxxxx`\n"
            "• Full pattern: `4532010000000000`\n\n"
            f"*Note:* Daily limit is {get_daily_limit()} attempts per user (unlimited cards per attempt).\n"
            "Type /cancel to cancel.",
            parse_mode='Markdown'
        )
        return
    elif text == "📊 Card Info":
        # Show user's card generation info
        user_id = update.effective_user.id
        daily_attempts = get_user_daily_attempts(user_id)
        max_attempts = get_daily_limit()
        remaining_attempts = max_attempts - daily_attempts
        is_admin_user = is_admin(user_id)
        
        info_text = f"📊 *Your Card Generation Info*\n\n"
        if is_admin_user:
            info_text += "👑 *Status:* Admin (Unlimited)\n"
        else:
            info_text += f"📈 *Generation Attempts Today:* {daily_attempts}/5\n"
            info_text += f"📉 *Remaining Attempts:* {remaining_attempts}\n\n"
            info_text += "💡 *Note:* You can generate unlimited cards per attempt!\n\n"
            if remaining_attempts == 0:
                info_text += "⚠️ *Daily limit reached!*\n"
                info_text += "Limit resets tomorrow at midnight.\n"
            else:
                info_text += "✅ You can generate more cards today!\n"
        
        await update.message.reply_text(
            info_text,
            parse_mode='Markdown'
        )
        return
    elif text == "📍 Generate Address":
        # Generate address with options
        keyboard_address = [
            [
                InlineKeyboardButton("📍 Random Country", callback_data="addr_basic"),
                InlineKeyboardButton("🇧🇩 Bangladesh", callback_data="addr_country_Bangladesh")
            ],
            [
                InlineKeyboardButton("🇮🇳 India", callback_data="addr_country_India"),
                InlineKeyboardButton("🇵🇰 Pakistan", callback_data="addr_country_Pakistan")
            ],
            [
                InlineKeyboardButton("🌍 More Countries", callback_data="addr_countries")
            ],
            [
                InlineKeyboardButton("📞 With Phone", callback_data="addr_phone"),
                InlineKeyboardButton("📋 Full Details", callback_data="addr_full")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard_address)
        
        await update.message.reply_text(
            "📍 *Address Generator*\n\n"
            "Choose a country or option:",
            parse_mode='Markdown',
            reply_markup=reply_markup
        )
        return
    
    # Check if user is in custom generate mode FIRST (before card detection)
    # This prevents BIN inputs with dates from being treated as cards
    if context.user_data.get('custom_generate'):
        if text.lower() == '/cancel':
            context.user_data['custom_generate'] = False
            context.user_data['custom_generate_step'] = None
            context.user_data['custom_bin'] = None
            await update.message.reply_text("❌ Custom generation cancelled.")
            return
        
        step = context.user_data.get('custom_generate_step', 'bin')
        
        if step == 'bin':
            # Step 1: Get BIN - support any length (6 or more)
            # Also check if date/year is included (format: BIN|MM|YYYY or BIN|MM|YY)
            parts = text.strip().split('|')
            bin_text = parts[0].strip()
            bin_cleaned = re.sub(r'[^0-9xX]', '', bin_text.replace(' ', '').upper())
            
            if len(bin_cleaned) >= 6:
                # Check if date/year is provided in the same message
                custom_month = None
                custom_year = None
                
                if len(parts) >= 3:
                    # Date/year provided with BIN (format: BIN|MM|YY or BIN|MM|YYYY)
                    try:
                        month_str = parts[1].strip()
                        year_str = parts[2].strip()
                        
                        # Validate month
                        if month_str.isdigit():
                            month = int(month_str)
                            if 1 <= month <= 12:
                                # Validate year
                                if year_str.isdigit():
                                    year = int(year_str)
                                    
                                    # Handle 2-digit years (00-99 -> 2000-2099)
                                    # But if year is > 50, assume it's 1900s (1951-1999)
                                    # If year is <= 50, assume it's 2000s (2000-2050)
                                    if year < 100:
                                        if year <= 50:
                                            year += 2000  # 00-50 -> 2000-2050
                                        else:
                                            year += 1900  # 51-99 -> 1951-1999 (but we'll validate this)
                                    
                                    # Validate year range (current year to +20 years)
                                    current_year = datetime.now().year
                                    if year < current_year:
                                        # Year in past, but allow if it's close (might be a typo)
                                        # Actually, reject past years for expiry dates
                                        pass  # Will be ignored
                                    elif year <= current_year + 20:
                                        custom_month = month
                                        custom_year = year
                                        # Store date for later use
                                        context.user_data['custom_month'] = custom_month
                                        context.user_data['custom_year'] = custom_year
                    except (ValueError, IndexError, AttributeError):
                        pass  # Invalid date format, ignore it and use random date
                
                context.user_data['custom_bin'] = bin_text
                context.user_data['custom_generate_step'] = 'quantity'
                
                daily_attempts = get_user_daily_attempts(user_id)
                max_attempts = get_daily_limit()
                remaining_attempts = max_attempts - daily_attempts
                
                # Show first 6-10 digits for display
                display_bin = bin_cleaned[:10] if len(bin_cleaned) > 10 else bin_cleaned
                date_info = ""
                if custom_month and custom_year:
                    date_info = f"\n✅ *Date Set: {custom_month:02d}|{custom_year}*\n"
                    # Skip date step since it's already provided
                    context.user_data['custom_date_provided'] = True
                else:
                    context.user_data['custom_date_provided'] = False
                
                # Show appropriate limit message
                if is_admin(user_id):
                    limit_msg = "*Note:* Admins can generate unlimited cards per attempt!"
                else:
                    limit_msg = "*Note:* Maximum 1000 cards per generation (unlimited attempts per day)."
                
                await update.message.reply_text(
                    f"✅ *BIN Received: `{display_bin}`*{date_info}\n"
                    f"Step 2/3: How many cards do you want to generate?\n\n"
                    f"{limit_msg}\n"
                    f"*Remaining Attempts:* {remaining_attempts}/{max_attempts} today\n\n"
                    f"Send a number (e.g., 1, 5, 10, 50, 100, 1000):\n\n"
                    f"Type /cancel to cancel.",
                    parse_mode='Markdown'
                )
            else:
                await update.message.reply_text("❌ Invalid BIN format. Please send a valid BIN (6+ digits).\n\n*Format:* `BIN` or `BIN|MM|YYYY`\n*Example:* `453201` or `453201|12|2025`", parse_mode='Markdown')
            return
        
        elif step == 'quantity':
            # Step 2: Get quantity
            try:
                quantity = int(text.strip())
                if quantity < 1:
                    await update.message.reply_text("❌ Quantity must be at least 1.")
                    return
                
                # Check quantity limit for non-admins (max 1000 cards)
                if not is_admin(user_id) and quantity > 1000:
                    await update.message.reply_text(f"❌ Maximum limit is 1000 cards per generation! You requested {quantity} cards.\n\nPlease enter a number between 1-1000.")
                    return
                
                # Check limit (attempt limit, not card count)
                can_gen, error_msg = can_generate_cards(user_id, quantity=quantity)
                if not can_gen:
                    await update.message.reply_text(f"❌ {error_msg}")
                    return
                
                context.user_data['custom_quantity'] = quantity
                
                # Check if date was already provided in step 1
                if context.user_data.get('custom_date_provided', False):
                    # Date already provided, skip to generation
                    bin_number = context.user_data.get('custom_bin')
                    custom_month = context.user_data.get('custom_month')
                    custom_year = context.user_data.get('custom_year')
                    
                    if not bin_number:
                        await update.message.reply_text("❌ Error: BIN not found. Please start over.")
                        context.user_data['custom_generate'] = False
                        return
                    
                    # Generate cards immediately
                    date_msg = f" with date {custom_month:02d}|{custom_year}" if custom_month and custom_year else " with random date"
                    await update.message.reply_text(f"🔄 Generating {quantity} card(s){date_msg}...")
                    cards, error = vcc_gen.generate_cards(bin_number, quantity=quantity, custom_month=custom_month, custom_year=custom_year)
                    
                    if error:
                        await update.message.reply_text(f"❌ Error: {error}")
                        context.user_data['custom_generate'] = False
                        return
                    
                    if cards:
                        update_stats(user_id, action='generate')
                        update_user_generation_attempt(user_id)
                        context.user_data['custom_generate'] = False
                        context.user_data['custom_generate_step'] = None
                        context.user_data['bin'] = bin_number
                        context.user_data['custom_bin'] = None
                        context.user_data['custom_quantity'] = None
                        context.user_data['custom_month'] = None
                        context.user_data['custom_year'] = None
                        context.user_data['custom_date_provided'] = False
                        
                        first_card = cards[0].split('|')[0]
                        card_type = vcc_gen.detect_card_type(first_card)
                        daily_attempts = get_user_daily_attempts(user_id)
                        remaining_attempts = 5 - daily_attempts
                        
                        header = f"✅ *{quantity} Custom Card(s) Generated!*\n\n"
                        header += f"*Card Type:* {card_type.upper()}\n\n"
                        header += "*Cards:*\n```\n"
                        cards_text = "\n".join(cards)
                        footer = "\n```\n\n"
                        max_attempts = get_daily_limit()
                        footer += f"📊 *Your Stats:* {daily_attempts}/{max_attempts} attempts today ({remaining_attempts} remaining)\n\n"
                        footer += "Send another BIN to generate more cards!"
                        
                        full_message = header + cards_text + footer
                        messages = split_long_message(full_message, max_length=4000)
                        
                        inline_keyboard = [
                            [InlineKeyboardButton("Generate 5 More", callback_data="gen_5")],
                            [InlineKeyboardButton("Generate 10 More", callback_data="gen_10")],
                            [InlineKeyboardButton("✨ Custom Generate", callback_data="custom_gen_menu")],
                        ]
                        inline_markup = InlineKeyboardMarkup(inline_keyboard)
                        
                        for i, msg in enumerate(messages):
                            if i == len(messages) - 1:
                                # Last message - only use Markdown if it's a single message (not split)
                                # If split, don't use Markdown to avoid parsing errors
                                if len(messages) == 1:
                                    await update.message.reply_text(
                                        msg,
                                        reply_markup=inline_markup,
                                        parse_mode='Markdown'
                                    )
                                else:
                                    # Message was split, don't use Markdown
                                    await update.message.reply_text(
                                        msg,
                                        reply_markup=inline_markup
                                    )
                            else:
                                # Don't use Markdown for split messages to avoid parsing errors
                                await update.message.reply_text(msg)
                else:
                    # Date not provided, ask for it
                    context.user_data['custom_generate_step'] = 'date'
                    current_year = datetime.now().year
                    await update.message.reply_text(
                        f"✅ *Quantity: {quantity}*\n\n"
                        f"Step 3/3: Enter expiry date (optional)\n\n"
                        f"*Format:* `MM|YYYY` or `MM|YY`\n"
                        f"*Examples:*\n"
                        f"• `12|2025` (December 2025)\n"
                        f"• `06|26` (June 2026)\n"
                        f"• `3|2027` (March 2027)\n\n"
                        f"*Or send:* `skip` to use random date\n\n"
                        f"Type /cancel to cancel.",
                        parse_mode='Markdown'
                    )
            except ValueError:
                await update.message.reply_text("❌ Invalid number. Please send a valid number (e.g., 1, 5, 10).")
            return
        
        elif step == 'date':
            # Step 3: Get date (optional)
            # BUT FIRST: Check if user is trying to send cards for checking instead
            # Check if it looks like a card (has | separator with 13+ digits)
            lines = [line.strip() for line in text.strip().split('\n') if line.strip()]
            looks_like_card = False
            
            for line in lines:
                card_number_clean = re.sub(r'[^0-9]', '', line)
                # If it has 13+ digits and contains |, count pipes - if 2+ pipes, it's likely a full card
                if len(card_number_clean) >= 13 and '|' in line and 'x' not in line.lower() and 'X' not in line:
                    # Count pipes - if 2 or more, it's likely a full card (card|mm|yyyy|cvv)
                    if line.count('|') >= 2:
                        looks_like_card = True
                        break
            
            # If it looks like a card, exit custom generate mode and process as card check
            if looks_like_card:
                # Clear custom generate mode
                context.user_data['custom_generate'] = False
                context.user_data['custom_generate_step'] = None
                context.user_data['custom_bin'] = None
                context.user_data['custom_quantity'] = None
                # Don't return - let it fall through to card checking logic below
            else:
                # It's not a card, process as date
                bin_number = context.user_data.get('custom_bin')
                quantity = context.user_data.get('custom_quantity')
                
                if not bin_number or not quantity:
                    await update.message.reply_text("❌ Error: Missing data. Please start over.")
                    context.user_data['custom_generate'] = False
                    return
                
                custom_month = None
                custom_year = None
                
                # Check if user wants to skip
                if text.strip().lower() != 'skip':
                    # Parse date input (format: MM|YYYY or MM|YY)
                    date_parts = text.strip().split('|')
                    if len(date_parts) == 2:
                        try:
                            month = int(date_parts[0].strip())
                            year = int(date_parts[1].strip())
                            
                            # Validate month
                            if month < 1 or month > 12:
                                await update.message.reply_text("❌ Invalid month. Month must be between 1-12.\n\nSend date again or type `skip` for random date.")
                                return
                            
                            # Handle 2-digit years
                            if year < 100:
                                year += 2000
                            
                            # Validate year
                            current_year = datetime.now().year
                            if year < current_year:
                                await update.message.reply_text(f"❌ Invalid year. Year must be {current_year} or later.\n\nSend date again or type `skip` for random date.")
                                return
                            if year > current_year + 20:
                                await update.message.reply_text(f"❌ Invalid year. Year must be within 20 years from now.\n\nSend date again or type `skip` for random date.")
                                return
                            
                            custom_month = month
                            custom_year = year
                        except ValueError:
                            await update.message.reply_text("❌ Invalid date format. Use format: `MM|YYYY` (e.g., `12|2025`)\n\nOr type `skip` for random date.", parse_mode='Markdown')
                            return
                    else:
                        await update.message.reply_text("❌ Invalid date format. Use format: `MM|YYYY` (e.g., `12|2025`)\n\nOr type `skip` for random date.", parse_mode='Markdown')
                        return
                
                # Generate cards
                date_msg = f" with date {custom_month:02d}|{custom_year}" if custom_month and custom_year else " with random date"
                await update.message.reply_text(f"🔄 Generating {quantity} card(s){date_msg}...")
                cards, error = vcc_gen.generate_cards(bin_number, quantity=quantity, custom_month=custom_month, custom_year=custom_year)
                
                if error:
                    await update.message.reply_text(f"❌ Error: {error}")
                    context.user_data['custom_generate'] = False
                    return
                
                if cards:
                    update_stats(user_id, action='generate')
                    update_user_generation_attempt(user_id)  # Update attempt count
                    context.user_data['custom_generate'] = False
                    context.user_data['custom_generate_step'] = None
                    context.user_data['bin'] = bin_number
                    context.user_data['custom_bin'] = None
                    context.user_data['custom_quantity'] = None
                
                first_card = cards[0].split('|')[0]
                card_type = vcc_gen.detect_card_type(first_card)
                daily_attempts = get_user_daily_attempts(user_id)
                remaining_attempts = 5 - daily_attempts
                
                # Build message with cards
                header = f"✅ *{quantity} Custom Card(s) Generated!*\n\n"
                header += f"*Card Type:* {card_type.upper()}\n\n"
                header += "*Cards:*\n```\n"
                cards_text = "\n".join(cards)
                footer = "\n```\n\n"
                max_attempts = get_daily_limit()
                footer += f"📊 *Your Stats:* {daily_attempts}/{max_attempts} attempts today ({remaining_attempts} remaining)\n\n"
                footer += "Send another BIN to generate more cards!"
                
                full_message = header + cards_text + footer
                
                # Split if too long
                messages = split_long_message(full_message, max_length=4000)
                
                inline_keyboard = [
                    [InlineKeyboardButton("Generate 5 More", callback_data="gen_5")],
                    [InlineKeyboardButton("Generate 10 More", callback_data="gen_10")],
                    [InlineKeyboardButton("⚙️ Custom Generate", callback_data="custom_gen_menu")],
                ]
                inline_markup = InlineKeyboardMarkup(inline_keyboard)
                
                # Send all messages
                for i, msg in enumerate(messages):
                    if i == len(messages) - 1:
                        # Last message gets the keyboard - only use Markdown if not split
                        if len(messages) == 1:
                            await update.message.reply_text(
                                msg,
                                reply_markup=inline_markup,
                                parse_mode='Markdown'
                            )
                        else:
                            # Message was split, don't use Markdown
                            await update.message.reply_text(
                                msg,
                                reply_markup=inline_markup
                            )
                    else:
                        # Other messages without keyboard - don't use Markdown to avoid parsing errors when split
                        await update.message.reply_text(msg)
        return
    
    # NOW check if input looks like cards (after custom generate mode check)
    # Check for multiple cards (separated by newlines) or single card
    lines = [line.strip() for line in text.strip().split('\n') if line.strip()]
    cards_to_check = []
    
    for line in lines:
        # Check if line looks like a card
        # Only treat as card if:
        # 1. First part (before |) has 13+ digits (actual card number length)
        # 2. OR the entire cleaned number is 13-19 digits (full card without separators)
        card_number_clean = re.sub(r'[^0-9]', '', line)
        
        # Check first part if it has | separator
        if '|' in line:
            first_part = line.split('|')[0].strip()
            first_part_clean = re.sub(r'[^0-9]', '', first_part)
            # Only treat as card if first part has 13+ digits
            if len(first_part_clean) >= 13 and 'x' not in line.lower() and 'X' not in line:
                cards_to_check.append(line)
        # Or if entire cleaned number is 13-19 digits (no | separator, just card number)
        elif 13 <= len(card_number_clean) <= 19 and 'x' not in line.lower() and 'X' not in line:
            cards_to_check.append(line)
    
    # Process card checking if cards were detected
    if cards_to_check:
        update_stats(user_id, action='check')
        
        # Show typing animation
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        
        # If single card, show detailed result
        if len(cards_to_check) == 1:
            # Show processing message
            processing_msg = await update.message.reply_text("🔍 *Checking card...*\n\n⏳ *Processing validation...*", parse_mode='Markdown')
            
            check_result = vcc_gen.check_card(cards_to_check[0])
            
            if 'error' in check_result:
                await processing_msg.edit_text(f"❌ {check_result['error']}")
                return
            
            # Update processing message
            await processing_msg.edit_text("🔍 *Checking card...*\n\n🌐 *Connecting to API...*", parse_mode='Markdown')
            
            # Try API check for enhanced info
            api_result = vcc_gen.check_card_with_api(cards_to_check[0])
            
            # Update processing message
            await processing_msg.edit_text("🔍 *Checking card...*\n\n✅ *Finalizing results...*", parse_mode='Markdown')
            
            # Format result with premium design
            card_display = f"{check_result['card_number'][:4]} {check_result['card_number'][4:8]} {check_result['card_number'][8:12]} {check_result['card_number'][12:]}"
            
            result = "🔍 *Premium CC Checker Result*\n\n"
            result += "━━━━━━━━━━━━━━━━━━━━\n\n"
            
            # Card Information
            result += "💳 *Card Information:*\n"
            result += f"• *Number:* `{card_display}`\n"
            result += f"• *Type:* {check_result['card_type'].upper() if check_result['card_type'] != 'unknown' else '❓ Unknown'}\n"
            result += f"• *BIN:* `{check_result['bin']}`\n"
            result += f"• *Length:* {check_result['card_length']} digits\n"
            
            # Add API info if available
            if api_result and 'card' in api_result:
                api_card = api_result['card']
                if 'bank' in api_card and api_card['bank']:
                    result += f"• *Bank:* {api_card['bank']}\n"
                if 'brand' in api_card and api_card['brand']:
                    result += f"• *Brand:* {api_card['brand']}\n"
                if 'category' in api_card and api_card['category']:
                    result += f"• *Category:* {api_card['category'].upper()}\n"
                if 'country' in api_card and api_card['country']:
                    country_info = api_card['country']
                    result += f"• *Country:* {country_info.get('emoji', '')} {country_info.get('name', 'N/A')} ({country_info.get('code', 'N/A')})\n"
                if 'status' in api_result:
                    status_emoji = "✅" if api_result['status'] == 'Live' else "❌" if api_result['status'] == 'Die' else "❓"
                    result += f"• *API Status:* {status_emoji} {api_result['status']}\n"
            
            result += "\n"
            
            # Validation Results
            result += "🔐 *Validation Results:*\n\n"
            
            # Length validation
            length_icon = "✅" if check_result['length_valid'] else "❌"
            result += f"{length_icon} *Card Length:* {check_result['length_message']}\n"
            
            # Luhn validation
            luhn_icon = "✅" if check_result['luhn_valid'] else "❌"
            result += f"{luhn_icon} *Luhn Check:* {check_result['luhn_message']}\n"
            
            # Expiry validation
            if check_result['expiry_valid'] is not None:
                expiry_icon = "✅" if check_result['expiry_valid'] else "❌"
                result += f"{expiry_icon} *Expiry Date:* {check_result['expiry_date']} - {check_result['expiry_message']}\n"
            else:
                result += "ℹ️ *Expiry Date:* Not provided\n"
            
            # CVV validation
            if check_result['cvv_valid'] is not None:
                cvv_icon = "✅" if check_result['cvv_valid'] else "❌"
                result += f"{cvv_icon} *CVV:* {check_result['cvv']} - {check_result['cvv_message']}\n"
            else:
                result += "ℹ️ *CVV:* Not provided\n"
            
            result += "\n━━━━━━━━━━━━━━━━━━━━\n\n"
            
            # Overall Status
            if check_result['overall_valid']:
                result += "✅ *Overall Status: VALID*\n\n"
                result += "✨ This card passes all validation checks!"
            else:
                result += "❌ *Overall Status: INVALID*\n\n"
                result += "⚠️ This card failed one or more validation checks."
            
            # Add action buttons
            inline_keyboard = [
                [
                    InlineKeyboardButton("🔄 Check Another", callback_data="menu_check"),
                    InlineKeyboardButton("✨ Generate Card", callback_data="custom_gen_menu")
                ]
            ]
            inline_markup = InlineKeyboardMarkup(inline_keyboard)
            
            # Edit the processing message with final result
            await processing_msg.edit_text(
                result,
                reply_markup=inline_markup,
                parse_mode='Markdown'
            )
        else:
            # Batch checking for multiple cards
            processing_msg = await update.message.reply_text(
                f"🔄 *Checking {len(cards_to_check)} card(s)...*\n\n"
                f"⏳ *Initializing batch check...*",
                parse_mode='Markdown'
            )
            
            # Separate lists for each status
            live_cards = []
            die_cards = []
            unknown_cards = []
            live_count = 0
            die_count = 0
            unknown_count = 0
            
            # Process cards with progress updates
            for i, card_input in enumerate(cards_to_check, 1):
                # Update progress every 5 cards or on first/last card
                if i == 1 or i % 5 == 0 or i == len(cards_to_check):
                    progress = int((i / len(cards_to_check)) * 100)
                    await processing_msg.edit_text(
                        f"🔄 *Checking {len(cards_to_check)} card(s)...*\n\n"
                        f"📊 *Progress: {i}/{len(cards_to_check)} ({progress}%)*\n"
                        f"⏳ *Validating card {i}...*",
                        parse_mode='Markdown'
                    )
                    # Show typing animation
                    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
                
                # Basic validation
                basic_check = vcc_gen.check_card(card_input)
                
                # API check
                api_result = vcc_gen.check_card_with_api(card_input)
                
                card_number = basic_check.get('card_number', '')
                card_display = f"{card_number[:4]} {card_number[4:8]} {card_number[8:12]} {card_number[12:]}" if card_number else card_input
                
                # Build card info
                card_info = card_display
                if basic_check.get('expiry_date'):
                    card_info += f" | {basic_check['expiry_date']}"
                if api_result and 'card' in api_result:
                    api_card = api_result['card']
                    if 'bank' in api_card and api_card['bank']:
                        card_info += f" | {api_card['bank']}"
                
                # Determine status and categorize
                if api_result and 'status' in api_result:
                    status = api_result['status']
                    if status == 'Live':
                        live_count += 1
                        live_cards.append(card_info)
                    elif status == 'Die':
                        die_count += 1
                        die_cards.append(card_info)
                    else:
                        unknown_count += 1
                        unknown_cards.append(card_info)
                else:
                    # Fallback to basic validation
                    if basic_check.get('overall_valid', False):
                        live_count += 1
                        live_cards.append(card_info)
                    else:
                        die_count += 1
                        die_cards.append(card_info)
            
            # Update processing message with final status
            await processing_msg.edit_text(
                f"🔄 *Checking {len(cards_to_check)} card(s)...*\n\n"
                f"✅ *Processing complete!*\n"
                f"📊 *Organizing results...*",
                parse_mode='Markdown'
            )
            
            # Delete processing message
            try:
                await processing_msg.delete()
            except:
                pass  # Ignore if deletion fails
            
            # Send summary first
            summary = f"🔍 *Batch Card Check Summary*\n\n"
            summary += f"━━━━━━━━━━━━━━━━━━━━\n\n"
            summary += f"*Total Cards:* {len(cards_to_check)}\n"
            summary += f"✅ *Live:* {live_count}\n"
            summary += f"❌ *Die:* {die_count}\n"
            summary += f"❓ *Unknown:* {unknown_count}\n\n"
            summary += f"━━━━━━━━━━━━━━━━━━━━"
            
            await update.message.reply_text(summary, parse_mode='Markdown')
            
            # Send Live cards separately
            if live_cards:
                live_header = f"✅ *LIVE CARDS* ({live_count})\n\n"
                live_header += "━━━━━━━━━━━━━━━━━━━━\n\n"
                live_header += "```\n"
                live_content = "\n".join(live_cards)
                live_footer = "\n```"
                
                live_message = live_header + live_content + live_footer
                live_messages = split_long_message(live_message, max_length=4000)
                
                for i, msg in enumerate(live_messages):
                    if i == len(live_messages) - 1:
                        # Last live message
                        if len(live_messages) == 1:
                            await update.message.reply_text(msg, parse_mode='Markdown')
                        else:
                            await update.message.reply_text(msg)
                    else:
                        await update.message.reply_text(msg)
            
            # Send Die cards separately
            if die_cards:
                die_header = f"❌ *DIE CARDS* ({die_count})\n\n"
                die_header += "━━━━━━━━━━━━━━━━━━━━\n\n"
                die_header += "```\n"
                die_content = "\n".join(die_cards)
                die_footer = "\n```"
                
                die_message = die_header + die_content + die_footer
                die_messages = split_long_message(die_message, max_length=4000)
                
                for i, msg in enumerate(die_messages):
                    if i == len(die_messages) - 1:
                        # Last die message
                        if len(die_messages) == 1:
                            await update.message.reply_text(msg, parse_mode='Markdown')
                        else:
                            await update.message.reply_text(msg)
                    else:
                        await update.message.reply_text(msg)
            
            # Send Unknown cards separately
            if unknown_cards:
                unknown_header = f"❓ *UNKNOWN CARDS* ({unknown_count})\n\n"
                unknown_header += "━━━━━━━━━━━━━━━━━━━━\n\n"
                unknown_header += "```\n"
                unknown_content = "\n".join(unknown_cards)
                unknown_footer = "\n```"
                
                unknown_message = unknown_header + unknown_content + unknown_footer
                unknown_messages = split_long_message(unknown_message, max_length=4000)
                
                for i, msg in enumerate(unknown_messages):
                    if i == len(unknown_messages) - 1:
                        # Last unknown message
                        if len(unknown_messages) == 1:
                            await update.message.reply_text(msg, parse_mode='Markdown')
                        else:
                            await update.message.reply_text(msg)
                    else:
                        await update.message.reply_text(msg)
            
            # Send action buttons at the end
            inline_keyboard = [
                [
                    InlineKeyboardButton("🔄 Check More", callback_data="menu_check"),
                    InlineKeyboardButton("✨ Generate Cards", callback_data="custom_gen_menu")
                ]
            ]
            inline_markup = InlineKeyboardMarkup(inline_keyboard)
            await update.message.reply_text("👇 *Use buttons below for more actions:*", reply_markup=inline_markup, parse_mode='Markdown')
        
        return
    
    # Check if it looks like a BIN (6 or more digits/characters) - support any length
    # BUT ONLY if cards were NOT detected (to avoid generating when user wants to check cards)
    # Also check if date/year is included (format: BIN|MM|YYYY)
    bin_cleaned = re.sub(r'[^0-9xX]', '', text.replace(' ', '').upper())
    
    # Make sure this is NOT a card (cards have 13+ digits, BINs typically have 6-12 digits)
    # Also check: if text has | and the first part has 13+ digits, it's a card, not a BIN
    is_card_not_bin = False
    if '|' in text:
        first_part = text.split('|')[0].strip()
        first_part_cleaned = re.sub(r'[^0-9]', '', first_part)
        if len(first_part_cleaned) >= 13:
            is_card_not_bin = True
    
    # Only process as BIN if:
    # 1. It's 6+ digits but less than 13 digits (or has x/X for pattern)
    # 2. It's NOT detected as a card
    # 3. Cards were NOT detected earlier
    if len(bin_cleaned) >= 6 and not is_card_not_bin and not cards_to_check:
        # Additional check: if the cleaned text has 13+ digits without x/X, it might be a card
        if len(bin_cleaned) >= 13 and 'x' not in text.lower() and 'X' not in text:
            # This looks like a card number, skip BIN generation
            pass
        else:
            # This looks like a BIN, proceed with generation
            # Check limit
            can_gen, error_msg = can_generate_cards(user_id, quantity=1)
            if not can_gen:
                await update.message.reply_text(f"❌ {error_msg}")
                return
            
            # Check if date/year is included in format: BIN|MM|YYYY or BIN|MM|YY
            custom_month = None
            custom_year = None
            parts = text.strip().split('|')
            
            if len(parts) >= 3:
                # Date/year provided
                try:
                    month = int(parts[1].strip())
                    year = int(parts[2].strip())
                    
                    # Validate month
                    if 1 <= month <= 12:
                        # Handle 2-digit years
                        if year < 100:
                            year += 2000
                        
                        # Validate year
                        current_year = datetime.now().year
                        if current_year <= year <= current_year + 20:
                            custom_month = month
                            custom_year = year
                except (ValueError, IndexError):
                    pass  # Invalid date format, use random date
            
            # Store BIN in user data (use original text to preserve format)
            context.user_data['bin'] = parts[0] if len(parts) > 0 else text
            context.user_data['quantity'] = 1
            
            # Generate cards
            cards, error = vcc_gen.generate_cards(parts[0] if len(parts) > 0 else text, quantity=1, custom_month=custom_month, custom_year=custom_year)
            
            if error:
                await update.message.reply_text(f"❌ Error: {error}")
                return
            
            if cards:
                update_stats(user_id, action='generate')
                update_user_generation_attempt(user_id)  # Update attempt count
                card_number = cards[0].split('|')[0]
                card_type = vcc_gen.detect_card_type(card_number)
                daily_attempts = get_user_daily_attempts(user_id)
                remaining_attempts = 5 - daily_attempts
                
                result = f"✅ *Card Generated!*\n\n"
                result += f"*Card Type:* {card_type.upper()}\n"
                result += f"*Card:* `{cards[0]}`\n\n"
                max_attempts = get_daily_limit()
                result += f"📊 *Your Stats:* {daily_attempts}/{max_attempts} attempts today ({remaining_attempts} remaining)\n\n"
                result += "Use buttons below for more options!"
                
                inline_keyboard = [
                    [InlineKeyboardButton("Generate 5 More", callback_data="gen_5")],
                    [InlineKeyboardButton("Generate 10 More", callback_data="gen_10")],
                    [InlineKeyboardButton("✨ Custom Generate", callback_data="custom_gen_menu")],
                    [InlineKeyboardButton("🔍 Check This Card", callback_data=f"check_{cards[0]}")],
                ]
                inline_markup = InlineKeyboardMarkup(inline_keyboard)
                
                await update.message.reply_text(
                    result,
                    reply_markup=inline_markup,
                    parse_mode='Markdown'
                )
                return
    
    # Default message if nothing matched
    if not cards_to_check:
        await update.message.reply_text(
            "Please send:\n"
            "• A BIN number (6+ digits) to generate cards\n"
            "• A BIN with date: `411111|12|2025` (optional)\n"
            "• A credit card number to check validity\n\n"
            "*Examples:*\n"
            "Generate: `411111xxxxxx`\n"
            "Generate with date: `411111|12|2025`\n"
            "Check: `4111111111111111|12|2025|123`\n\n"
            "💡 *Tip:* Use ✨ Custom Generate for more options!\n\n"
            "Or use the buttons below! 👇",
            parse_mode='Markdown',
            reply_markup=keyboard
        )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button callbacks"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data.startswith("gen_"):
        quantity = int(data.split("_")[1])
        user_id = query.from_user.id
        
        # Check limit
        can_gen, error_msg = can_generate_cards(user_id, quantity=quantity)
        if not can_gen:
            await query.answer(error_msg, show_alert=True)
            return
        
        # Get BIN from user data or ask for it
        bin_number = context.user_data.get('bin')
        
        if not bin_number:
            await query.edit_message_text(
                "Please send me a BIN number first!\n"
                "Example: `411111xxxxxx`",
                parse_mode='Markdown'
            )
            return
        
        # Show generating message
        await query.edit_message_text("🔄 Generating cards...")
        
        # Generate cards
        cards, error = vcc_gen.generate_cards(bin_number, quantity=quantity)
        
        if error:
            await query.edit_message_text(f"❌ Error: {error}")
            return
        
        if cards:
            update_stats(user_id, action='generate')
            update_user_generation_attempt(user_id)  # Update attempt count
            # Detect card type from first card
            first_card = cards[0].split('|')[0]
            card_type = vcc_gen.detect_card_type(first_card)
            daily_attempts = get_user_daily_attempts(user_id)
            remaining_attempts = 5 - daily_attempts
            
            # Build message with cards
            header = f"✅ *{quantity} Card(s) Generated!*\n\n"
            header += f"*Card Type:* {card_type.upper()}\n\n"
            header += "*Cards:*\n```\n"
            cards_text = "\n".join(cards)
            footer = "\n```\n\n"
            footer += f"📊 *Your Stats:* {daily_attempts}/5 attempts today ({remaining_attempts} remaining)\n\n"
            footer += "Send another BIN to generate more cards!"
            
            full_message = header + cards_text + footer
            
            # Split if too long
            messages = split_long_message(full_message, max_length=4000)
            
            keyboard = [
                [InlineKeyboardButton("Generate 5 More", callback_data="gen_5")],
                [InlineKeyboardButton("Generate 10 More", callback_data="gen_10")],
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            # Send all messages
            for i, msg in enumerate(messages):
                if i == 0:
                    # First message edits the query message - only use Markdown if not split
                    if len(messages) == 1:
                        await query.edit_message_text(
                            msg,
                            reply_markup=reply_markup,
                            parse_mode='Markdown'
                        )
                    else:
                        # Message was split, don't use Markdown
                        await query.edit_message_text(
                            msg,
                            reply_markup=None
                        )
                else:
                    # Other messages send as new messages - don't use Markdown to avoid parsing errors when split
                    if i == len(messages) - 1:
                        await query.message.reply_text(
                            msg,
                            reply_markup=reply_markup
                        )
                    else:
                        await query.message.reply_text(msg)
    
    elif data.startswith("check_"):
        # Handle check-related callbacks
        if data == "check_help_format":
            help_text = """
📝 *Card Check Format Help*

*Supported Formats:*

1️⃣ *Card Number Only*
   Format: `CARD_NUMBER`
   Example: `4111111111111111`
   Checks: Luhn, Card Type, Length

2️⃣ *Card + Expiry Date*
   Format: `CARD_NUMBER|MM|YYYY`
   Example: `4111111111111111|12|2025`
   Checks: Luhn, Card Type, Expiry Date

3️⃣ *Full Card Details*
   Format: `CARD_NUMBER|MM|YYYY|CVV`
   Example: `4111111111111111|12|2025|123`
   Checks: Luhn, Card Type, Expiry Date, CVV

*Note:* You can use `MM|YY` for 2-digit year (e.g., `12|25` = December 2025)
            """
            await query.edit_message_text(help_text, parse_mode='Markdown')
            await query.answer()
            return
        
        elif data == "check_help_luhn":
            help_text = """
❓ *What is Luhn Algorithm?*

The Luhn algorithm is a simple checksum formula used to validate credit card numbers.

*How it works:*
1. Starting from the right, double every second digit
2. If doubling results in a two-digit number, subtract 9
3. Sum all digits
4. If the sum is divisible by 10, the card is valid

*Example:*
Card: `4111111111111111`
✅ Valid Luhn check

*Purpose:*
• Detects typing errors
• Validates card number structure
• Used by payment processors

⚠️ Note: Valid Luhn doesn't mean the card is active or has funds!
            """
            await query.edit_message_text(help_text, parse_mode='Markdown')
            await query.answer()
            return
        
        elif data == "check_generate_test":
            # Generate a test card for checking
            test_card = vcc_gen.generate_cards("411111xxxxxx", quantity=1)
            if test_card[0]:
                card = test_card[0][0]
                await query.edit_message_text(
                    f"🔄 *Test Card Generated*\n\n"
                    f"`{card}`\n\n"
                    f"Copy this card and send it to check its validity!",
                    parse_mode='Markdown'
                )
            await query.answer("Test card generated!")
            return
        
        elif data == "check_batch_mode":
            # Batch check mode instructions
            await query.edit_message_text(
                "📦 *Batch Card Checker*\n\n"
                "Send me multiple cards (one per line) to check them all at once!\n\n"
                "*Format:*\n"
                "```\n"
                "4111111111111111|12|2025|123\n"
                "5555555555554444|06|2026|456\n"
                "378282246310005|12|2025|1234\n"
                "```\n\n"
                "💡 *Tip:* Just paste your cards (one per line) and send!",
                parse_mode='Markdown'
            )
            await query.answer()
            return
        
        # Check a specific card
        user_id = query.from_user.id
        card_input = data.replace("check_", "", 1)
        update_stats(user_id, action='check')
        
        # Show typing animation
        await context.bot.send_chat_action(chat_id=query.message.chat_id, action=ChatAction.TYPING)
        
        # Show processing message
        await query.answer("🔍 Checking card...")
        await query.edit_message_text("🔍 *Checking card...*\n\n⏳ *Processing validation...*", parse_mode='Markdown')
        
        check_result = vcc_gen.check_card(card_input)
        
        if 'error' in check_result:
            await query.edit_message_text(f"❌ {check_result['error']}")
            return
        
        # Update processing message
        await query.edit_message_text("🔍 *Checking card...*\n\n🌐 *Connecting to API...*", parse_mode='Markdown')
        
        # Try API check for enhanced info
        api_result = vcc_gen.check_card_with_api(card_input)
        
        # Update processing message
        await query.edit_message_text("🔍 *Checking card...*\n\n✅ *Finalizing results...*", parse_mode='Markdown')
        
        # Format result with premium design
        card_display = f"{check_result['card_number'][:4]} {check_result['card_number'][4:8]} {check_result['card_number'][8:12]} {check_result['card_number'][12:]}"
        
        result = "🔍 *Premium CC Checker Result*\n\n"
        result += "━━━━━━━━━━━━━━━━━━━━\n\n"
        
        # Card Information
        result += "💳 *Card Information:*\n"
        result += f"• *Number:* `{card_display}`\n"
        result += f"• *Type:* {check_result['card_type'].upper() if check_result['card_type'] != 'unknown' else '❓ Unknown'}\n"
        result += f"• *BIN:* `{check_result['bin']}`\n"
        result += f"• *Length:* {check_result['card_length']} digits\n"
        
        # Add API info if available
        if api_result and 'card' in api_result:
            api_card = api_result['card']
            if 'bank' in api_card and api_card['bank']:
                result += f"• *Bank:* {api_card['bank']}\n"
            if 'brand' in api_card and api_card['brand']:
                result += f"• *Brand:* {api_card['brand']}\n"
            if 'category' in api_card and api_card['category']:
                result += f"• *Category:* {api_card['category'].upper()}\n"
            if 'country' in api_card and api_card['country']:
                country_info = api_card['country']
                result += f"• *Country:* {country_info.get('emoji', '')} {country_info.get('name', 'N/A')} ({country_info.get('code', 'N/A')})\n"
            if 'status' in api_result:
                status_emoji = "✅" if api_result['status'] == 'Live' else "❌" if api_result['status'] == 'Die' else "❓"
                result += f"• *API Status:* {status_emoji} {api_result['status']}\n"
        
        result += "\n"
        
        # Validation Results
        result += "🔐 *Validation Results:*\n\n"
        
        # Length validation
        length_icon = "✅" if check_result['length_valid'] else "❌"
        result += f"{length_icon} *Card Length:* {check_result['length_message']}\n"
        
        # Luhn validation
        luhn_icon = "✅" if check_result['luhn_valid'] else "❌"
        result += f"{luhn_icon} *Luhn Check:* {check_result['luhn_message']}\n"
        
        # Expiry validation
        if check_result['expiry_valid'] is not None:
            expiry_icon = "✅" if check_result['expiry_valid'] else "❌"
            result += f"{expiry_icon} *Expiry Date:* {check_result['expiry_date']} - {check_result['expiry_message']}\n"
        else:
            result += "ℹ️ *Expiry Date:* Not provided\n"
        
        # CVV validation
        if check_result['cvv_valid'] is not None:
            cvv_icon = "✅" if check_result['cvv_valid'] else "❌"
            result += f"{cvv_icon} *CVV:* {check_result['cvv']} - {check_result['cvv_message']}\n"
        else:
            result += "ℹ️ *CVV:* Not provided\n"
        
        result += "\n━━━━━━━━━━━━━━━━━━━━\n\n"
        
        # Overall Status
        if check_result['overall_valid']:
            result += "✅ *Overall Status: VALID*\n\n"
            result += "✨ This card passes all validation checks!"
        else:
            result += "❌ *Overall Status: INVALID*\n\n"
            result += "⚠️ This card failed one or more validation checks."
        
        # Add action buttons
        keyboard = [
            [
                InlineKeyboardButton("🔄 Check Another", callback_data="menu_check"),
                InlineKeyboardButton("✨ Generate Card", callback_data="custom_gen_menu")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        # Edit processing message with final result
        await query.edit_message_text(result, parse_mode='Markdown', reply_markup=reply_markup)
    
    elif data == "menu_gen":
        await query.edit_message_text(
            "Send me a BIN number (6+ digits) to generate cards.\n\n"
            "Example: `411111xxxxxx`",
            parse_mode='Markdown'
        )
    
    elif data == "menu_check":
        await query.edit_message_text(
            "Send me a credit card to check:\n\n"
            "*Format:*\n"
            "`4111111111111111|12|2025|123`\n\n"
            "Or just: `4111111111111111`",
            parse_mode='Markdown'
        )
    
    elif data == "custom_gen_menu":
        # Custom generate menu from button
        user_id = query.from_user.id
        context.user_data['custom_generate'] = True
        context.user_data['custom_generate_step'] = 'bin'
        
        # Show appropriate limit message
        if is_admin(user_id):
            limit_note = f"*Note:* Admins have unlimited attempts and unlimited cards per generation."
        else:
            limit_note = f"*Note:* Daily limit is {get_daily_limit()} attempts per user (max 1000 cards per generation)."
        
        await query.edit_message_text(
            "✨ *Custom Card Generation*\n\n"
            "Step 1/3: Send me your BIN number (6+ digits).\n\n"
            "*Format:*\n"
            "• BIN only: `453201`\n"
            "• With x: `453201xxxxxx`\n"
            "• Full pattern: `4532010000000000`\n"
            "• BIN with date: `453201|12|2025` or `453201|12|25`\n\n"
            f"{limit_note}\n"
            "Type /cancel to cancel.",
            parse_mode='Markdown'
        )
    
    elif data.startswith("quick_"):
        # Quick generate from button
        user_id = query.from_user.id
        
        # Check limit
        can_gen, error_msg = can_generate_cards(user_id, quantity=1)
        if not can_gen:
            await query.answer(error_msg, show_alert=True)
            return
        
        bin_number = data.replace("quick_", "", 1)
        context.user_data['bin'] = bin_number
        
        await query.edit_message_text("🔄 Generating card...")
        
        cards, error = vcc_gen.generate_cards(bin_number, quantity=1)
        
        if error:
            await query.edit_message_text(f"❌ Error: {error}")
            return
        
        if cards:
            update_stats(user_id, action='generate')
            update_user_generation_attempt(user_id)  # Update attempt count
            card_number = cards[0].split('|')[0]
            card_type = vcc_gen.detect_card_type(card_number)
            daily_attempts = get_user_daily_attempts(user_id)
            remaining_attempts = 5 - daily_attempts
            
            result = f"✅ *Card Generated!*\n\n"
            result += f"*Card Type:* {card_type.upper()}\n"
            result += f"*Card:* `{cards[0]}`\n\n"
            max_attempts = get_daily_limit()
            result += f"📊 *Your Stats:* {daily_attempts}/{max_attempts} attempts today ({remaining_attempts} remaining)\n\n"
            result += "Use buttons to generate more or check this card!"
            
            keyboard = [
                [
                    InlineKeyboardButton("Generate 5 More", callback_data="gen_5"),
                    InlineKeyboardButton("Check This Card", callback_data=f"check_{cards[0]}")
                ],
                [
                    InlineKeyboardButton("Generate 10 More", callback_data="gen_10")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        await query.edit_message_text(
            result,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    
    elif data.startswith("admin_"):
        # Admin panel handlers
        user_id = query.from_user.id
        
        if not is_admin(user_id):
            await query.answer("❌ Access denied. You are not an admin.", show_alert=True)
            return
        
        if data == "admin_stats":
            # Detailed statistics
            uptime = datetime.now() - bot_stats['start_time']
            days = uptime.days
            hours, remainder = divmod(uptime.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            
            # Top commands
            top_commands = sorted(bot_stats['commands_count'].items(), key=lambda x: x[1], reverse=True)[:5]
            top_cmd_text = "\n".join([f"• {cmd}: {count}" for cmd, count in top_commands])
            
            # Recent users (last 7 days)
            recent_dates = sorted(bot_stats['users_by_date'].items(), reverse=True)[:7]
            recent_users_text = "\n".join([f"• {date}: {count} users" for date, count in recent_dates])
            
            stats_text = f"""📊 *Detailed Statistics*

*Bot Info:*
• Status: ✅ Online
• Uptime: {days}d {hours}h {minutes}m
• Start Time: {bot_stats['start_time'].strftime('%Y-%m-%d %H:%M:%S')}

*Users:*
• Total Users: {len(bot_stats['total_users'])}
• Total Commands: {bot_stats['total_commands']}

*Actions:*
• Cards Generated: {bot_stats['cards_generated']}
• Cards Checked: {bot_stats['cards_checked']}
• Addresses Generated: {bot_stats['addresses_generated']}

*Top Commands:*
{top_cmd_text if top_cmd_text else '• No commands yet'}

*Recent Activity (Last 7 Days):*
{recent_users_text if recent_users_text else '• No activity yet'}"""
            
            keyboard = [
                [InlineKeyboardButton("🔄 Refresh", callback_data="admin_refresh")],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                stats_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_users":
            total_users = len(bot_stats['total_users'])
            users_text = f"""👥 *User Statistics*

*Total Users:* {total_users}

*User Activity:*
• Active Today: {bot_stats['users_by_date'].get(datetime.now().strftime('%Y-%m-%d'), 0)}
• Active This Week: {sum(bot_stats['users_by_date'].values())}

*Note:* User IDs are stored for statistics only."""
            
            keyboard = [
                [InlineKeyboardButton("📋 Export User List", callback_data="admin_export_users")],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                users_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_broadcast":
            context.user_data[f'admin_broadcast_{user_id}'] = True
            await query.edit_message_text(
                "📢 *Broadcast Message*\n\n"
                "Send me the message you want to broadcast to all users.\n\n"
                "⚠️ *Warning:* This will send a message to all users who have used the bot.\n\n"
                "Type /cancel to cancel.",
                parse_mode='Markdown'
            )
            await query.answer("Send your broadcast message now")
        
        elif data == "admin_commands":
            commands_text = "📝 *Command Statistics*\n\n"
            if bot_stats['commands_count']:
                sorted_commands = sorted(bot_stats['commands_count'].items(), key=lambda x: x[1], reverse=True)
                for cmd, count in sorted_commands:
                    commands_text += f"• `/{cmd}`: {count} times\n"
            else:
                commands_text += "• No commands executed yet"
            
            keyboard = [
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                commands_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_refresh":
            await query.answer("🔄 Refreshing statistics...")
            # Refresh admin panel
            keyboard = [
                [
                    InlineKeyboardButton("📊 Statistics", callback_data="admin_stats"),
                    InlineKeyboardButton("👥 Users", callback_data="admin_users")
                ],
                [
                    InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
                    InlineKeyboardButton("📝 Commands", callback_data="admin_commands")
                ],
                [
                    InlineKeyboardButton("🔄 Refresh Stats", callback_data="admin_refresh"),
                    InlineKeyboardButton("⚙️ Settings", callback_data="admin_settings")
                ],
                [
                    InlineKeyboardButton("📋 Export Data", callback_data="admin_export"),
                    InlineKeyboardButton("🗑️ Clear Stats", callback_data="admin_clear")
                ],
                [
                    InlineKeyboardButton("💳 Manage BINs", callback_data="admin_bins"),
                    InlineKeyboardButton("⚙️ Generation Limit", callback_data="admin_limit")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            uptime = datetime.now() - bot_stats['start_time']
            days = uptime.days
            hours, remainder = divmod(uptime.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            
            admin_text = f"""🔐 *Admin Panel*

*Bot Status:* ✅ Online
*Uptime:* {days}d {hours}h {minutes}m
*Total Users:* {len(bot_stats['total_users'])}
*Total Commands:* {bot_stats['total_commands']}

*Quick Stats:*
• Cards Generated: {bot_stats['cards_generated']}
• Cards Checked: {bot_stats['cards_checked']}
• Addresses Generated: {bot_stats['addresses_generated']}

Choose an option:"""
            
            await query.edit_message_text(
                admin_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_settings":
            admin_ids_text = ', '.join(map(str, ADMIN_IDS)) if ADMIN_IDS else 'No admins configured'
            settings_text = f"""⚙️ Admin Settings

Current Configuration:
• Admin IDs: {len(ADMIN_IDS)} admin(s)
• Bot Token: Configured ✅
• Statistics: Enabled ✅

Admin IDs:
{admin_ids_text}

Note: To add admin IDs, edit the ADMIN_IDS list in bot.py"""
            
            keyboard = [
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                settings_text,
                reply_markup=reply_markup
            )
        
        elif data == "admin_export":
            uptime_days = (datetime.now() - bot_stats['start_time']).days
            export_text = f"""📋 *Export Data*

*Available Data:*
• Total Users: {len(bot_stats['total_users'])}
• Statistics: Available
• Command Logs: Available

*Export Format:*
```
Total Users: {len(bot_stats['total_users'])}
Total Commands: {bot_stats['total_commands']}
Cards Generated: {bot_stats['cards_generated']}
Cards Checked: {bot_stats['cards_checked']}
Addresses Generated: {bot_stats['addresses_generated']}
Uptime Days: {uptime_days}
```"""
            
            keyboard = [
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                export_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_clear":
            keyboard = [
                [
                    InlineKeyboardButton("✅ Yes, Clear All", callback_data="admin_clear_confirm"),
                    InlineKeyboardButton("❌ Cancel", callback_data="admin_back")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                "🗑️ *Clear Statistics*\n\n"
                "⚠️ *Warning:* This will clear all statistics!\n\n"
                "Are you sure you want to continue?",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_clear_confirm":
            bot_stats['total_users'].clear()
            bot_stats['total_commands'] = 0
            bot_stats['cards_generated'] = 0
            bot_stats['cards_checked'] = 0
            bot_stats['addresses_generated'] = 0
            bot_stats['commands_count'].clear()
            bot_stats['users_by_date'].clear()
            bot_stats['user_daily_cards'].clear()
            bot_stats['user_daily_attempts'].clear()
            bot_stats['start_time'] = datetime.now()
            save_stats()  # Save cleared stats to file
            
            await query.answer("✅ Statistics cleared!")
            await query.edit_message_text(
                "✅ *Statistics Cleared*\n\n"
                "All statistics have been reset.",
                parse_mode='Markdown'
            )
        
        elif data == "admin_bins":
            # BIN Management
            total_bins = sum(len(bins) for bins in common_bins.values())
            bins_text = f"""💳 *BIN Management*

*Total BINs:* {total_bins}
• Visa: {len(common_bins['visa'])}
• Mastercard: {len(common_bins['mastercard'])}
• Amex: {len(common_bins['amex'])}
• Discover: {len(common_bins['discover'])}

*Options:*"""
            
            keyboard = [
                [
                    InlineKeyboardButton("➕ Add BIN", callback_data="admin_bin_add"),
                    InlineKeyboardButton("📋 View BINs", callback_data="admin_bin_view")
                ],
                [
                    InlineKeyboardButton("✏️ Edit BIN", callback_data="admin_bin_edit"),
                    InlineKeyboardButton("🗑️ Delete BIN", callback_data="admin_bin_delete")
                ],
                [
                    InlineKeyboardButton("📤 Export BINs", callback_data="admin_bin_export")
                ],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                bins_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_bin_add":
            # Add BIN - show card type selection
            keyboard = [
                [
                    InlineKeyboardButton("💳 Visa", callback_data="admin_bin_add_visa"),
                    InlineKeyboardButton("💳 Mastercard", callback_data="admin_bin_add_mastercard")
                ],
                [
                    InlineKeyboardButton("💳 Amex", callback_data="admin_bin_add_amex"),
                    InlineKeyboardButton("💳 Discover", callback_data="admin_bin_add_discover")
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="admin_bins")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                "➕ *Add New BIN*\n\n"
                "Select card type:",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data.startswith("admin_bin_add_"):
            # Set card type and ask for BIN
            card_type = data.replace("admin_bin_add_", "")
            context.user_data[f'admin_bin_type_{user_id}'] = card_type
            context.user_data[f'admin_bin_add_{user_id}'] = True
            context.user_data[f'admin_bin_step_{user_id}'] = 'bin'  # Step: bin or description
            
            await query.edit_message_text(
                f"➕ *Add {card_type.upper()} BIN*\n\n"
                "Step 1/2: Send me the BIN (6 digits) or full card number.\n\n"
                "Format:\n"
                "• BIN only: `453201`\n"
                "• Full card: `4532015112830366`\n\n"
                "Type /cancel to cancel.",
                parse_mode='Markdown'
            )
            await query.answer("Send the BIN number now")
        
        elif data == "admin_bin_view":
            # View all BINs
            result = "📋 *All BINs*\n\n"
            
            if common_bins['visa']:
                result += "*Visa BINs:*\n"
                for i, (bin_num, desc) in enumerate(common_bins['visa'], 1):
                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                    result += f"{i}. `{display_bin}` - {desc}\n"
                result += "\n"
            
            if common_bins['mastercard']:
                result += "*Mastercard BINs:*\n"
                for i, (bin_num, desc) in enumerate(common_bins['mastercard'], 1):
                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                    result += f"{i}. `{display_bin}` - {desc}\n"
                result += "\n"
            
            if common_bins['amex']:
                result += "*Amex BINs:*\n"
                for i, (bin_num, desc) in enumerate(common_bins['amex'], 1):
                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                    result += f"{i}. `{display_bin}` - {desc}\n"
                result += "\n"
            
            if common_bins['discover']:
                result += "*Discover BINs:*\n"
                for i, (bin_num, desc) in enumerate(common_bins['discover'], 1):
                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                    result += f"{i}. `{display_bin}` - {desc}\n"
            
            if not any(common_bins.values()):
                result += "No BINs added yet."
            
            keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_bins")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                result,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_bin_edit":
            # Edit BIN - show list with edit buttons
            total_bins = sum(len(bins) for bins in common_bins.values())
            if total_bins == 0:
                await query.answer("No BINs to edit", show_alert=True)
                return
            
            result = "✏️ *Edit BIN*\n\n"
            result += "Select BIN to edit:\n\n"
            
            keyboard = []
            for card_type in ['visa', 'mastercard', 'amex', 'discover']:
                if common_bins[card_type]:
                    result += f"*{card_type.upper()}:*\n"
                    for i, (bin_num, desc) in enumerate(common_bins[card_type]):
                        display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                        result += f"• `{display_bin}` - {desc}\n"
                        # Shorten button text to avoid 64 char limit
                        button_text = f"✏️ {display_bin}"
                        if len(button_text) > 60:
                            button_text = f"✏️ {display_bin[:50]}"
                        keyboard.append([
                            InlineKeyboardButton(
                                button_text,
                                callback_data=f"admin_bin_edit_{card_type}_{i}"
                            )
                        ])
                    result += "\n"
            
            keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="admin_bins")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                result,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data.startswith("admin_bin_edit_"):
            # Edit specific BIN - show edit options
            try:
                parts = data.replace("admin_bin_edit_", "").split("_")
                if len(parts) < 2:
                    await query.answer("❌ Invalid edit request", show_alert=True)
                    return
                
                card_type = parts[0]
                index = int(parts[1])
                
                if card_type not in common_bins:
                    await query.answer("❌ Invalid card type", show_alert=True)
                    return
                
                if 0 <= index < len(common_bins[card_type]):
                    # Store edit info
                    context.user_data[f'admin_bin_edit_type_{user_id}'] = card_type
                    context.user_data[f'admin_bin_edit_index_{user_id}'] = index
                    context.user_data[f'admin_bin_editing_{user_id}'] = True
                    
                    bin_num, desc = common_bins[card_type][index]
                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                    
                    keyboard = [
                        [
                            InlineKeyboardButton("✏️ Edit BIN Number", callback_data=f"admin_bin_edit_bin_{card_type}_{index}"),
                            InlineKeyboardButton("✏️ Edit Description", callback_data=f"admin_bin_edit_desc_{card_type}_{index}")
                        ],
                        [InlineKeyboardButton("🔙 Back", callback_data="admin_bin_edit")]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    await query.edit_message_text(
                        f"✏️ *Edit BIN*\n\n"
                        f"*Current BIN:* `{display_bin}`\n"
                        f"*Current Description:* {desc}\n\n"
                        f"Select what you want to edit:",
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
                else:
                    await query.answer("❌ Invalid BIN index", show_alert=True)
            except (ValueError, IndexError) as e:
                logger.error(f"Error editing BIN: {str(e)}")
                await query.answer("❌ Error editing BIN. Please try again.", show_alert=True)
        
        elif data.startswith("admin_bin_edit_bin_"):
            # Edit BIN number
            try:
                parts = data.replace("admin_bin_edit_bin_", "").split("_")
                if len(parts) < 2:
                    await query.answer("❌ Invalid request", show_alert=True)
                    return
                
                card_type = parts[0]
                index = int(parts[1])
                
                context.user_data[f'admin_bin_edit_type_{user_id}'] = card_type
                context.user_data[f'admin_bin_edit_index_{user_id}'] = index
                context.user_data[f'admin_bin_edit_field_{user_id}'] = 'bin'
                context.user_data[f'admin_bin_editing_{user_id}'] = True
                
                await query.edit_message_text(
                    f"✏️ *Edit BIN Number*\n\n"
                    f"Send me the new BIN (6 digits) or full card number.\n\n"
                    f"Format:\n"
                    f"• BIN only: `453201`\n"
                    f"• Full card: `4532015112830366`\n\n"
                    f"Type /cancel to cancel.",
                    parse_mode='Markdown'
                )
                await query.answer("Send the new BIN number")
            except (ValueError, IndexError) as e:
                logger.error(f"Error: {str(e)}")
                await query.answer("❌ Error. Please try again.", show_alert=True)
        
        elif data.startswith("admin_bin_edit_desc_"):
            # Edit description
            try:
                parts = data.replace("admin_bin_edit_desc_", "").split("_")
                if len(parts) < 2:
                    await query.answer("❌ Invalid request", show_alert=True)
                    return
                
                card_type = parts[0]
                index = int(parts[1])
                
                context.user_data[f'admin_bin_edit_type_{user_id}'] = card_type
                context.user_data[f'admin_bin_edit_index_{user_id}'] = index
                context.user_data[f'admin_bin_edit_field_{user_id}'] = 'description'
                context.user_data[f'admin_bin_editing_{user_id}'] = True
                
                current_desc = common_bins[card_type][index][1]
                
                await query.edit_message_text(
                    f"✏️ *Edit Description*\n\n"
                    f"*Current Description:* {current_desc}\n\n"
                    f"Send me the new description/text for this BIN.\n\n"
                    f"Type /cancel to cancel.",
                    parse_mode='Markdown'
                )
                await query.answer("Send the new description")
            except (ValueError, IndexError) as e:
                logger.error(f"Error: {str(e)}")
                await query.answer("❌ Error. Please try again.", show_alert=True)
        
        elif data == "admin_bin_delete":
            # Delete BIN - show list with delete buttons
            total_bins = sum(len(bins) for bins in common_bins.values())
            if total_bins == 0:
                await query.answer("No BINs to delete", show_alert=True)
                return
            
            result = "🗑️ *Delete BIN*\n\n"
            result += "Select BIN to delete:\n\n"
            
            keyboard = []
            for card_type in ['visa', 'mastercard', 'amex', 'discover']:
                if common_bins[card_type]:
                    result += f"*{card_type.upper()}:*\n"
                    for i, (bin_num, desc) in enumerate(common_bins[card_type]):
                        display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                        result += f"• `{display_bin}` - {desc}\n"
                        # Shorten button text to avoid 64 char limit
                        button_text = f"🗑️ {display_bin}"
                        if len(button_text) > 60:
                            button_text = f"🗑️ {display_bin[:50]}"
                        keyboard.append([
                            InlineKeyboardButton(
                                button_text,
                                callback_data=f"admin_bin_del_{card_type}_{i}"
                            )
                        ])
                    result += "\n"
            
            keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="admin_bins")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                result,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data.startswith("admin_bin_del_"):
            # Delete specific BIN
            try:
                parts = data.replace("admin_bin_del_", "").split("_")
                if len(parts) < 2:
                    await query.answer("❌ Invalid delete request", show_alert=True)
                    return
                
                card_type = parts[0]
                index = int(parts[1])
                
                if card_type not in common_bins:
                    await query.answer("❌ Invalid card type", show_alert=True)
                    return
                
                if 0 <= index < len(common_bins[card_type]):
                    deleted_bin = common_bins[card_type].pop(index)
                    save_bins()  # Save to file
                    bin_display = deleted_bin[0][:6] if len(deleted_bin[0]) > 6 else deleted_bin[0]
                    await query.answer(f"✅ BIN {bin_display} deleted!")
                    
                    # Refresh delete view
                    total_bins = sum(len(bins) for bins in common_bins.values())
                    if total_bins == 0:
                        keyboard = [[InlineKeyboardButton("🔙 Back to BIN Management", callback_data="admin_bins")]]
                        reply_markup = InlineKeyboardMarkup(keyboard)
                        await query.edit_message_text(
                            "✅ *BIN Deleted Successfully!*\n\n"
                            "No BINs remaining.",
                            parse_mode='Markdown',
                            reply_markup=reply_markup
                        )
                    else:
                        # Show updated list
                        result = "🗑️ *Delete BIN*\n\n"
                        result += "Select BIN to delete:\n\n"
                        
                        keyboard = []
                        for ct in ['visa', 'mastercard', 'amex', 'discover']:
                            if common_bins[ct]:
                                result += f"*{ct.upper()}:*\n"
                                for i, (bin_num, desc) in enumerate(common_bins[ct]):
                                    display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                                    result += f"• `{display_bin}` - {desc}\n"
                                    # Shorten button text to avoid 64 char limit
                                    button_text = f"🗑️ {display_bin}"
                                    if len(button_text) > 60:
                                        button_text = f"🗑️ {display_bin[:50]}"
                                    keyboard.append([
                                        InlineKeyboardButton(
                                            button_text,
                                            callback_data=f"admin_bin_del_{ct}_{i}"
                                        )
                                    ])
                                result += "\n"
                        
                        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="admin_bins")])
                        reply_markup = InlineKeyboardMarkup(keyboard)
                        
                        await query.edit_message_text(
                            result,
                            parse_mode='Markdown',
                            reply_markup=reply_markup
                        )
                else:
                    await query.answer("❌ Invalid BIN index", show_alert=True)
            except (ValueError, IndexError) as e:
                logger.error(f"Error deleting BIN: {str(e)}")
                await query.answer("❌ Error deleting BIN. Please try again.", show_alert=True)
        
        elif data == "admin_bin_export":
            # Export BINs
            export_text = "📤 *Export BINs*\n\n"
            export_text += "```\n"
            for card_type in ['visa', 'mastercard', 'amex', 'discover']:
                if common_bins[card_type]:
                    export_text += f"{card_type.upper()}:\n"
                    for bin_num, desc in common_bins[card_type]:
                        display_bin = bin_num[:6] if len(bin_num) > 6 else bin_num
                        export_text += f"  {display_bin} - {desc}\n"
            export_text += "```"
            
            if not any(common_bins.values()):
                export_text = "📤 *Export BINs*\n\nNo BINs to export."
            
            keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_bins")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                export_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_limit":
            # Generation limit management
            current_limit = get_daily_limit()
            limit_text = f"""⚙️ *Generation Limit Settings*

*Current Daily Limit:* {current_limit} attempts per user

*What is this?*
This controls how many times a user can generate cards per day. Each attempt can generate unlimited cards.

*Options:*"""
            
            keyboard = [
                [
                    InlineKeyboardButton("➕ Increase (+1)", callback_data="admin_limit_inc"),
                    InlineKeyboardButton("➖ Decrease (-1)", callback_data="admin_limit_dec")
                ],
                [
                    InlineKeyboardButton("🔢 Set Custom", callback_data="admin_limit_set"),
                    InlineKeyboardButton("🔄 Reset to 5", callback_data="admin_limit_reset")
                ],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                limit_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_limit_inc":
            # Increase limit by 1
            current_limit = get_daily_limit()
            new_limit = current_limit + 1
            bot_config['daily_generation_limit'] = new_limit
            save_config()
            await query.answer(f"✅ Limit increased to {new_limit}")
            # Refresh the limit page
            limit_text = f"""⚙️ *Generation Limit Settings*

*Current Daily Limit:* {new_limit} attempts per user

*What is this?*
This controls how many times a user can generate cards per day. Each attempt can generate unlimited cards.

*Options:*"""
            
            keyboard = [
                [
                    InlineKeyboardButton("➕ Increase (+1)", callback_data="admin_limit_inc"),
                    InlineKeyboardButton("➖ Decrease (-1)", callback_data="admin_limit_dec")
                ],
                [
                    InlineKeyboardButton("🔢 Set Custom", callback_data="admin_limit_set"),
                    InlineKeyboardButton("🔄 Reset to 5", callback_data="admin_limit_reset")
                ],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                limit_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_limit_dec":
            # Decrease limit by 1
            current_limit = get_daily_limit()
            if current_limit > 1:
                new_limit = current_limit - 1
                bot_config['daily_generation_limit'] = new_limit
                save_config()
                await query.answer(f"✅ Limit decreased to {new_limit}")
                # Refresh the limit page
                limit_text = f"""⚙️ *Generation Limit Settings*

*Current Daily Limit:* {new_limit} attempts per user

*What is this?*
This controls how many times a user can generate cards per day. Each attempt can generate unlimited cards.

*Options:*"""
                
                keyboard = [
                    [
                        InlineKeyboardButton("➕ Increase (+1)", callback_data="admin_limit_inc"),
                        InlineKeyboardButton("➖ Decrease (-1)", callback_data="admin_limit_dec")
                    ],
                    [
                        InlineKeyboardButton("🔢 Set Custom", callback_data="admin_limit_set"),
                        InlineKeyboardButton("🔄 Reset to 5", callback_data="admin_limit_reset")
                    ],
                    [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await query.edit_message_text(
                    limit_text,
                    parse_mode='Markdown',
                    reply_markup=reply_markup
                )
            else:
                await query.answer("❌ Limit cannot be less than 1", show_alert=True)
        
        elif data == "admin_limit_reset":
            # Reset to default (5)
            bot_config['daily_generation_limit'] = 5
            save_config()
            await query.answer("✅ Limit reset to 5")
            # Refresh the limit page
            limit_text = f"""⚙️ *Generation Limit Settings*

*Current Daily Limit:* 5 attempts per user

*What is this?*
This controls how many times a user can generate cards per day. Each attempt can generate unlimited cards.

*Options:*"""
            
            keyboard = [
                [
                    InlineKeyboardButton("➕ Increase (+1)", callback_data="admin_limit_inc"),
                    InlineKeyboardButton("➖ Decrease (-1)", callback_data="admin_limit_dec")
                ],
                [
                    InlineKeyboardButton("🔢 Set Custom", callback_data="admin_limit_set"),
                    InlineKeyboardButton("🔄 Reset to 5", callback_data="admin_limit_reset")
                ],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                limit_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data == "admin_limit_set":
            # Set custom limit - ask for input
            context.user_data[f'admin_limit_set_{user_id}'] = True
            await query.edit_message_text(
                "🔢 *Set Custom Generation Limit*\n\n"
                "Send me the number of attempts per day (1-100):\n\n"
                "Example: `10` for 10 attempts per day\n\n"
                "Type /cancel to cancel.",
                parse_mode='Markdown'
            )
            await query.answer("Send the limit number")
        
        elif data == "admin_back":
            keyboard = [
                [
                    InlineKeyboardButton("📊 Statistics", callback_data="admin_stats"),
                    InlineKeyboardButton("👥 Users", callback_data="admin_users")
                ],
                [
                    InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
                    InlineKeyboardButton("📝 Commands", callback_data="admin_commands")
                ],
                [
                    InlineKeyboardButton("🔄 Refresh Stats", callback_data="admin_refresh"),
                    InlineKeyboardButton("⚙️ Settings", callback_data="admin_settings")
                ],
                [
                    InlineKeyboardButton("📋 Export Data", callback_data="admin_export"),
                    InlineKeyboardButton("🗑️ Clear Stats", callback_data="admin_clear")
                ],
                [
                    InlineKeyboardButton("💳 Manage BINs", callback_data="admin_bins"),
                    InlineKeyboardButton("⚙️ Generation Limit", callback_data="admin_limit")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            uptime = datetime.now() - bot_stats['start_time']
            days = uptime.days
            hours, remainder = divmod(uptime.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            
            admin_text = f"""🔐 *Admin Panel*

*Bot Status:* ✅ Online
*Uptime:* {days}d {hours}h {minutes}m
*Total Users:* {len(bot_stats['total_users'])}
*Total Commands:* {bot_stats['total_commands']}

*Quick Stats:*
• Cards Generated: {bot_stats['cards_generated']}
• Cards Checked: {bot_stats['cards_checked']}
• Addresses Generated: {bot_stats['addresses_generated']}

Choose an option:"""
            
            await query.edit_message_text(
                admin_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
    
    elif data.startswith("bin_"):
        # BIN Finder handlers
        await query.answer()
        
        # Use global common_bins (managed by admin)
        
        if data == "bin_visa":
            result = "💳 *Visa BINs*\n\n"
            if common_bins['visa']:
                result += "*Common Visa BINs:*\n\n"
                keyboard = []
                for bin_num, desc in common_bins['visa'][:8]:
                    if len(bin_num) == 6:
                        display_bin = f"{bin_num}xxxxxx"
                    else:
                        display_bin = bin_num[:6] + "xxxxxx"
                    result += f"• `{display_bin}` - {desc}\n"
                    keyboard.append([
                        InlineKeyboardButton(f"Use {display_bin}", callback_data=f"use_bin_{bin_num[:6]}")
                    ])
                keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="bin_back")])
            else:
                result += "No BINs available.\n\nPlease enter your own BIN manually."
                keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="bin_back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        elif data == "bin_mastercard":
            result = "💳 *Mastercard BINs*\n\n"
            if common_bins['mastercard']:
                result += "*Common Mastercard BINs:*\n\n"
                keyboard = []
                for bin_num, desc in common_bins['mastercard'][:8]:
                    if len(bin_num) == 6:
                        display_bin = f"{bin_num}xxxxxx"
                    else:
                        display_bin = bin_num[:6] + "xxxxxx"
                    result += f"• `{display_bin}` - {desc}\n"
                    keyboard.append([
                        InlineKeyboardButton(f"Use {display_bin}", callback_data=f"use_bin_{bin_num[:6]}")
                    ])
                keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="bin_back")])
            else:
                result += "No BINs available.\n\nPlease enter your own BIN manually."
                keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="bin_back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        elif data == "bin_amex":
            result = "💳 *American Express BINs*\n\n"
            if common_bins['amex']:
                result += "*Common Amex BINs:*\n\n"
                keyboard = []
                for bin_num, desc in common_bins['amex'][:8]:
                    if len(bin_num) == 6:
                        display_bin = f"{bin_num}xxxxxx"
                    else:
                        display_bin = bin_num[:6] + "xxxxxx"
                    result += f"• `{display_bin}` - {desc}\n"
                    keyboard.append([
                        InlineKeyboardButton(f"Use {display_bin}", callback_data=f"use_bin_{bin_num[:6]}")
                    ])
                keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="bin_back")])
            else:
                result += "No BINs available.\n\nPlease enter your own BIN manually."
                keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="bin_back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        elif data == "bin_discover":
            result = "💳 *Discover BINs*\n\n"
            if common_bins['discover']:
                result += "*Common Discover BINs:*\n\n"
                keyboard = []
                for bin_num, desc in common_bins['discover'][:8]:
                    if len(bin_num) == 6:
                        display_bin = f"{bin_num}xxxxxx"
                    else:
                        display_bin = bin_num[:6] + "xxxxxx"
                    result += f"• `{display_bin}` - {desc}\n"
                    keyboard.append([
                        InlineKeyboardButton(f"Use {display_bin}", callback_data=f"use_bin_{bin_num[:6]}")
                    ])
                keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="bin_back")])
            else:
                result += "No BINs available.\n\nPlease enter your own BIN manually."
                keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="bin_back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        elif data == "bin_all":
            result = "🌍 *All Common BINs*\n\n"
            has_bins = False
            
            if common_bins['visa']:
                result += "*Visa:*\n"
                for bin_num, desc in common_bins['visa'][:3]:
                    display_bin = bin_num[:6] + "xxxxxx" if len(bin_num) > 6 else f"{bin_num}xxxxxx"
                    result += f"• `{display_bin}`\n"
                has_bins = True
            
            if common_bins['mastercard']:
                result += "\n*Mastercard:*\n"
                for bin_num, desc in common_bins['mastercard'][:3]:
                    display_bin = bin_num[:6] + "xxxxxx" if len(bin_num) > 6 else f"{bin_num}xxxxxx"
                    result += f"• `{display_bin}`\n"
                has_bins = True
            
            if common_bins['amex']:
                result += "\n*Amex:*\n"
                for bin_num, desc in common_bins['amex'][:3]:
                    display_bin = bin_num[:6] + "xxxxxx" if len(bin_num) > 6 else f"{bin_num}xxxxxx"
                    result += f"• `{display_bin}`\n"
                has_bins = True
            
            if common_bins['discover']:
                result += "\n*Discover:*\n"
                for bin_num, desc in common_bins['discover'][:3]:
                    display_bin = bin_num[:6] + "xxxxxx" if len(bin_num) > 6 else f"{bin_num}xxxxxx"
                    result += f"• `{display_bin}`\n"
                has_bins = True
            
            if not has_bins:
                result += "No BINs available.\n\nPlease enter your own BIN manually."
            
            keyboard = [
                [
                    InlineKeyboardButton("💳 Visa", callback_data="bin_visa"),
                    InlineKeyboardButton("💳 Mastercard", callback_data="bin_mastercard")
                ],
                [
                    InlineKeyboardButton("💳 Amex", callback_data="bin_amex"),
                    InlineKeyboardButton("💳 Discover", callback_data="bin_discover")
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="bin_back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
        elif data == "bin_back":
            bin_finder_text = """🔍 *BIN Finder*

Choose a card type to see common BINs:

*What is a BIN?*
BIN (Bank Identification Number) is the first 6 digits of a credit card that identify the bank and card type.

*How to use:*
1. Select a card type below
2. Choose a BIN from the list
3. Use it to generate cards!"""
            
            keyboard_bin = [
                [
                    InlineKeyboardButton("💳 Visa", callback_data="bin_visa"),
                    InlineKeyboardButton("💳 Mastercard", callback_data="bin_mastercard")
                ],
                [
                    InlineKeyboardButton("💳 Amex", callback_data="bin_amex"),
                    InlineKeyboardButton("💳 Discover", callback_data="bin_discover")
                ],
                [
                    InlineKeyboardButton("🌍 All BINs", callback_data="bin_all")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard_bin)
            
            await query.edit_message_text(
                bin_finder_text,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
            return
        
        await query.edit_message_text(
            result,
            parse_mode='Markdown',
            reply_markup=reply_markup
        )
    
    elif data.startswith("use_bin_"):
        # Use selected BIN to generate cards
        user_id = query.from_user.id
        
        # Check limit
        can_gen, error_msg = can_generate_cards(user_id, quantity=1)
        if not can_gen:
            await query.answer(error_msg, show_alert=True)
            return
        
        bin_number = data.replace("use_bin_", "")
        bin_with_x = f"{bin_number}xxxxxx"
        
        # Store BIN in user data
        context.user_data['bin'] = bin_with_x
        
        # Generate cards
        cards, error = vcc_gen.generate_cards(bin_with_x, quantity=1)
        
        if error:
            await query.answer(f"Error: {error}", show_alert=True)
            return
        
        if cards:
            update_stats(user_id, action='generate')
            update_user_generation_attempt(user_id)  # Update attempt count
            card_number = cards[0].split('|')[0]
            card_type = vcc_gen.detect_card_type(card_number)
            daily_attempts = get_user_daily_attempts(user_id)
            remaining_attempts = 5 - daily_attempts
            
            result = f"✅ *Card Generated with BIN {bin_number}*\n\n"
            result += f"*Card Type:* {card_type.upper()}\n"
            result += f"*Card:* `{cards[0]}`\n\n"
            max_attempts = get_daily_limit()
            result += f"📊 *Your Stats:* {daily_attempts}/{max_attempts} attempts today ({remaining_attempts} remaining)\n\n"
            result += "Use buttons below for more options!"
            
            inline_keyboard = [
                [InlineKeyboardButton("Generate 5 More", callback_data="gen_5")],
                [InlineKeyboardButton("Generate 10 More", callback_data="gen_10")],
                [InlineKeyboardButton("Check This Card", callback_data=f"check_{cards[0]}")],
                [InlineKeyboardButton("🔍 Find Another BIN", callback_data="bin_back")]
            ]
            inline_markup = InlineKeyboardMarkup(inline_keyboard)
            
            await query.edit_message_text(
                result,
                reply_markup=inline_markup,
                parse_mode='Markdown'
            )
    
    elif data.startswith("addr_"):
        # Address generation handlers
        await query.edit_message_text("📍 Generating address...")
        
        if data == "addr_countries":
            # Show all countries
            keyboard = [
                [
                    InlineKeyboardButton("🇧🇩 Bangladesh", callback_data="addr_country_Bangladesh"),
                    InlineKeyboardButton("🇮🇳 India", callback_data="addr_country_India"),
                    InlineKeyboardButton("🇵🇰 Pakistan", callback_data="addr_country_Pakistan")
                ],
                [
                    InlineKeyboardButton("🇳🇵 Nepal", callback_data="addr_country_Nepal"),
                    InlineKeyboardButton("🇱🇰 Sri Lanka", callback_data="addr_country_Sri Lanka"),
                    InlineKeyboardButton("🇹🇭 Thailand", callback_data="addr_country_Thailand")
                ],
                [
                    InlineKeyboardButton("🇲🇾 Malaysia", callback_data="addr_country_Malaysia"),
                    InlineKeyboardButton("🇸🇬 Singapore", callback_data="addr_country_Singapore"),
                    InlineKeyboardButton("🇮🇩 Indonesia", callback_data="addr_country_Indonesia")
                ],
                [
                    InlineKeyboardButton("🇵🇭 Philippines", callback_data="addr_country_Philippines"),
                    InlineKeyboardButton("🇻🇳 Vietnam", callback_data="addr_country_Vietnam"),
                    InlineKeyboardButton("🇯🇵 Japan", callback_data="addr_country_Japan")
                ],
                [
                    InlineKeyboardButton("🇰🇷 South Korea", callback_data="addr_country_South Korea"),
                    InlineKeyboardButton("🇨🇳 China", callback_data="addr_country_China"),
                    InlineKeyboardButton("🇧🇷 Brazil", callback_data="addr_country_Brazil")
                ],
                [
                    InlineKeyboardButton("🇲🇽 Mexico", callback_data="addr_country_Mexico"),
                    InlineKeyboardButton("🇺🇸 USA", callback_data="addr_country_United States"),
                    InlineKeyboardButton("🇬🇧 UK", callback_data="addr_country_United Kingdom")
                ],
                [
                    InlineKeyboardButton("🔙 Back", callback_data="addr_back"),
                    InlineKeyboardButton("📍 Random", callback_data="addr_basic")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(
                "🌍 *Select Country*\n\nChoose a country to generate address:",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
            return
        
        elif data == "addr_back":
            # Go back to main address menu
            keyboard_address = [
                [
                    InlineKeyboardButton("📍 Random Country", callback_data="addr_basic"),
                    InlineKeyboardButton("🇧🇩 Bangladesh", callback_data="addr_country_Bangladesh")
                ],
                [
                    InlineKeyboardButton("🇮🇳 India", callback_data="addr_country_India"),
                    InlineKeyboardButton("🇵🇰 Pakistan", callback_data="addr_country_Pakistan")
                ],
                [
                    InlineKeyboardButton("🌍 More Countries", callback_data="addr_countries")
                ],
                [
                    InlineKeyboardButton("📞 With Phone", callback_data="addr_phone"),
                    InlineKeyboardButton("📋 Full Details", callback_data="addr_full")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard_address)
            await query.edit_message_text(
                "📍 *Address Generator*\n\nChoose a country or option:",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
            return
        
        elif data.startswith("addr_country_"):
            # Country-specific address
            user_id = query.from_user.id
            country = data.replace("addr_country_", "", 1)
            addr = address_gen.generate_full_address(include_phone=False, include_email=False, country=country, include_area=True)
            update_stats(user_id, action='address')
            result = f"📍 *Address Generated - {country}*\n\n"
            result += f"```\n{addr['full_address']}\n```"
            result += f"\n*City:* {addr['city']}\n"
            result += f"*State/Division:* {addr['state']}\n"
            result += f"*Postal Code:* {addr['zip']}"
            
        elif data == "addr_basic":
            user_id = query.from_user.id
            addr = address_gen.generate_full_address(include_phone=False, include_email=False, include_area=True)
            update_stats(user_id, action='address')
            result = f"📍 *Address Generated - {addr['country']}*\n\n"
            result += f"```\n{addr['full_address']}\n```"
            result += f"\n*City:* {addr['city']}\n"
            result += f"*State/Division:* {addr['state']}\n"
            result += f"*Postal Code:* {addr['zip']}"
            
        elif data == "addr_phone":
            user_id = query.from_user.id
            addr = address_gen.generate_full_address(include_phone=True, include_email=False, include_area=True)
            update_stats(user_id, action='address')
            result = f"📍 *Address with Phone - {addr['country']}*\n\n"
            result += f"```\n{addr['full_address']}\n```\n\n"
            result += f"📞 *Phone:* `{addr['phone']}`\n"
            result += f"*City:* {addr['city']} | *State:* {addr['state']} | *Postal:* {addr['zip']}"
            
        elif data == "addr_email":
            user_id = query.from_user.id
            addr = address_gen.generate_full_address(include_phone=False, include_email=True, include_area=True)
            update_stats(user_id, action='address')
            result = f"📍 *Address with Email - {addr['country']}*\n\n"
            result += f"```\n{addr['full_address']}\n```\n\n"
            result += f"📧 *Email:* `{addr['email']}`\n"
            result += f"*City:* {addr['city']} | *State:* {addr['state']} | *Postal:* {addr['zip']}"
            
        elif data == "addr_full":
            user_id = query.from_user.id
            addr = address_gen.generate_full_address(include_phone=True, include_email=True, include_area=True)
            update_stats(user_id, action='address')
            result = f"📍 *Full Address Details - {addr['country']}*\n\n"
            result += f"```\n{addr['full_address']}\n```\n\n"
            result += f"📞 *Phone:* `{addr['phone']}`\n"
            result += f"📧 *Email:* `{addr['email']}`\n"
            result += f"*City:* {addr['city']} | *State:* {addr['state']} | *Postal:* {addr['zip']}"
            
        elif data == "addr_5":
            # Generate 5 addresses
            user_id = query.from_user.id
            result = "📍 *5 Addresses Generated*\n\n"
            for i in range(5):
                addr = address_gen.generate_full_address(include_phone=False, include_email=False, include_area=True)
                update_stats(user_id, action='address')
                result += f"*Address {i+1} - {addr['country']}:*\n"
                result += f"```\n{addr['full_address']}\n```\n"
                result += f"*City:* {addr['city']} | *State:* {addr['state']} | *Postal:* {addr['zip']}\n\n"
        
        keyboard = [
            [
                InlineKeyboardButton("📍 Generate Another", callback_data="addr_basic"),
                InlineKeyboardButton("📋 Full Details", callback_data="addr_full")
            ],
            [
                InlineKeyboardButton("🇧🇩 Bangladesh", callback_data="addr_country_Bangladesh"),
                InlineKeyboardButton("🌍 More Countries", callback_data="addr_countries")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            result,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )


def main():
    """Start the bot"""
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Register handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("generate", generate_command))
    application.add_handler(CommandHandler("check", check_command))
    application.add_handler(CommandHandler("address", address_command))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Save data on shutdown
    def save_data_on_shutdown():
        save_stats()
        save_bins()
        logger.info("Data saved on shutdown")
    
    # Register shutdown handler
    import atexit
    atexit.register(save_data_on_shutdown)
    
    # Start the bot
    logger.info("Bot is starting...")
    logger.info(f"Loaded {len(bot_stats['total_users'])} users and {sum(len(b) for b in common_bins.values())} BINs from storage")
    
    try:
        application.run_polling(allowed_updates=Update.ALL_TYPES)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    finally:
        save_data_on_shutdown()


if __name__ == '__main__':
    main()

