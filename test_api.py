"""Test script for Detection Control API."""
import requests
import time
import sys

BASE_URL = "http://localhost:8000"


def test_health():
    """Test health check endpoint."""
    print("🔍 Testing health check...")
    try:
        response = requests.get(f"{BASE_URL}/")
        print(f"✅ Status: {response.status_code}")
        print(f"   Response: {response.json()}")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_status():
    """Test status endpoint."""
    print("\n🔍 Testing detection status...")
    try:
        response = requests.get(f"{BASE_URL}/detection/status")
        print(f"✅ Status: {response.status_code}")
        data = response.json()
        print(f"   Detection Enabled: {data['enabled']}")
        print(f"   Camera ID: {data['camera_id']}")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_enable():
    """Test enable detection."""
    print("\n🔍 Testing detection enable...")
    try:
        response = requests.post(f"{BASE_URL}/detection/enable")
        print(f"✅ Status: {response.status_code}")
        data = response.json()
        print(f"   Enabled: {data['enabled']}")
        print(f"   Message: {data['message']}")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_disable():
    """Test disable detection."""
    print("\n🔍 Testing detection disable...")
    try:
        response = requests.post(f"{BASE_URL}/detection/disable")
        print(f"✅ Status: {response.status_code}")
        data = response.json()
        print(f"   Enabled: {data['enabled']}")
        print(f"   Message: {data['message']}")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_reset_cooldown():
    """Test cooldown reset."""
    print("\n🔍 Testing cooldown reset...")
    try:
        response = requests.post(f"{BASE_URL}/detection/reset-cooldown")
        print(f"✅ Status: {response.status_code}")
        data = response.json()
        print(f"   Success: {data['success']}")
        print(f"   Message: {data['message']}")
        print(f"   Classes Reset: {data['classes_reset']}")
        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def main():
    """Run all tests."""
    print("=" * 60)
    print("Detection Control API - Test Suite")
    print("=" * 60)
    
    # Test health
    if not test_health():
        print("\n❌ API server is not running!")
        print("   Please start the detection system first.")
        sys.exit(1)
    
    # Test status
    test_status()
    
    # Test enable
    test_enable()
    time.sleep(1)
    test_status()
    
    # Test cooldown reset
    test_reset_cooldown()
    time.sleep(1)
    
    # Test disable
    test_disable()
    time.sleep(1)
    test_status()
    
    # Re-enable and reset cooldown
    test_enable()
    time.sleep(1)
    test_reset_cooldown()
    time.sleep(1)
    test_status()
    
    print("\n" + "=" * 60)
    print("✅ All tests completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()
