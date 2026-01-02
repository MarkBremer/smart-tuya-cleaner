import asyncio
import time
import hmac
import hashlib
import requests
import json
import bleak
import argparse
import os
from dotenv import load_dotenv
from datetime import datetime
import sys

load_dotenv()

# === Config ===
ACCESS_ID = os.getenv("ACCESS_ID")
ACCESS_SECRET = os.getenv("ACCESS_SECRET")
DEVICE_ID = os.getenv("DEVICE_ID")
REGION = os.getenv("REGION")  # eu / us / cn

BASE_URL = f"https://openapi.tuya{REGION}.com"

# global token
ACCESS_TOKEN = None

async def scan_bluetooth_devices():
    device_mac = []

    print("[INFO] Scanning for Bluetooth devices...")
    devices = await bleak.BleakScanner.discover(timeout=15.0)
    for d in devices:
        print(f"[BT] {d.address} - {d.name}")
        device_mac.append(d.address)

    return device_mac

async def wait_for_ble_to_vanish(blacklist=[], breaktime="2000"):
    print("[INFO] Waiting for Bluetooth devices to vanish...")
    while True:
        now = datetime.now().strftime("%H%M")
        print(f"[INFO] Current time: {now}")

        if now >= breaktime:
            print(f"[INFO] Breaktime reached: {breaktime}. Exiting wait loop.")
            sys.exit(1)

        devices = await scan_bluetooth_devices()

        present = [mac for mac in blacklist if mac in devices]

        if present:
            print(f"[WARN] Blacklisted devices still present: {', '.join(present)}. Waiting 10 seconds...")
            await asyncio.sleep(10)
        else:
            print("[INFO] No blacklisted devices found.")
            return

# === Token Funktion ===
def get_token():
    global ACCESS_TOKEN
    timestamp = str(int(time.time() * 1000))
    string_to_sign = "GET\n{}\n\n/v1.0/token?grant_type=1".format(
        hashlib.sha256("".encode("utf-8")).hexdigest()
    )
    sign_str = ACCESS_ID + timestamp + string_to_sign
    sign = hmac.new(
        ACCESS_SECRET.encode("utf-8"),
        sign_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest().upper()

    headers = {
        "client_id": ACCESS_ID,
        "sign": sign,
        "t": timestamp,
        "sign_method": "HMAC-SHA256",
        "Content-Type": "application/json"
    }

    resp = requests.get(f"{BASE_URL}/v1.0/token?grant_type=1", headers=headers)
    data = resp.json()
    if data.get("success"):
        ACCESS_TOKEN = data["result"]["access_token"]
        print(f"[INFO] Token obtained, valid until: {data['result']['expire_time']}")
    else:
        raise Exception(f"[ERROR] Token could not be obtained: {data}")

# === Request Sign ===
def build_headers(path: str, method="POST", body=None):
    global ACCESS_TOKEN
    if body is None:
        body = {}

    t = str(int(time.time() * 1000))
    content_hash = hashlib.sha256(json.dumps(body).encode("utf-8")).hexdigest()
    string_to_sign = "{}\n{}\n\n{}".format(method, content_hash, path)
    sign_str = ACCESS_ID + ACCESS_TOKEN + t + string_to_sign
    sign = hmac.new(
        ACCESS_SECRET.encode("utf-8"),
        sign_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest().upper()

    headers = {
        "client_id": ACCESS_ID,
        "sign": sign,
        "t": t,
        "sign_method": "HMAC-SHA256",
        "access_token": ACCESS_TOKEN,
        "Content-Type": "application/json"
    }
    return headers

# === Vacuum Command ===
def send_command(command_code: str, value=True):
    path = f"/v1.0/devices/{DEVICE_ID}/commands"
    headers = build_headers(path, method="POST", body={"commands":[{"code":command_code,"value":value}]})
    resp = requests.post(f"{BASE_URL}{path}", headers=headers, json={"commands":[{"code":command_code,"value":value}]})
    data = resp.json()
    if data.get("success"):
        print(f"[OK] Command {command_code} successfully sent.")
    else:
        print(f"[FAIL] Command {command_code} failed: {data}")

def set_suction_mode(mode="gentle"):
    global ACCESS_TOKEN
    if not ACCESS_TOKEN:
        get_token()

    path = f"/v1.0/devices/{DEVICE_ID}/commands"
    t = str(int(time.time() * 1000))
    body = {"commands":[{"code":"suction","value":mode}]}

    content_hash = hashlib.sha256(json.dumps(body).encode("utf-8")).hexdigest()
    string_to_sign = "POST\n{}\n\n{}".format(content_hash, path)
    sign_str = ACCESS_ID + ACCESS_TOKEN + t + string_to_sign
    sign = hmac.new(
        ACCESS_SECRET.encode("utf-8"),
        sign_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest().upper()

    headers = {
        "client_id": ACCESS_ID,
        "access_token": ACCESS_TOKEN,
        "t": t,
        "sign_method": "HMAC-SHA256",
        "sign": sign,
        "Content-Type": "application/json"
    }

    resp = requests.post(f"{BASE_URL}{path}", headers=headers, json=body)
    data = resp.json()
    if data.get("success"):
        print(f"[OK] Suction mode set to '{mode}'.")
    else:
        print(f"[FAIL] Suction mode could not be changed: {data}")

async def main():
    parser = argparse.ArgumentParser(description="Control the Airrobo vacuum cleaner.")
    parser.add_argument("--mode", type=str, default="gentle", help="Suction mode to set (gentle, normal, strong)")
    parser.add_argument("--blacklist", nargs='*', default=[], help="List of blacklisted Bluetooth MAC addresses")
    parser.add_argument("--breaktime", type=str, default="2000", help="Time (HHMM) to stop waiting for BLE devices")
    args = parser.parse_args()

    print("[INFO] Checking Bluetooth devices...")
    await wait_for_ble_to_vanish(args.blacklist, args.breaktime)
    print("[INFO] Getting Token...")
    get_token()

    print(f"[INFO] Setting suction mode to '{args.mode}' and starting vacuum cleaner...")
    set_suction_mode(args.mode)

    print("[INFO] Starting vacuum cleaner...")
    send_command("power_go", True)

# === Main ===
if __name__ == "__main__":
    asyncio.run(main())
