#!/usr/bin/env python3
"""Extract all commands from the Windows RoboMaster app decompiled code."""
import re
import json
from pathlib import Path

def extract_keys(cs_file: Path):
    """Extract DJIKeys enum with KeyProperty attributes."""
    content = cs_file.read_text()
    
    # Find all enum entries with KeyProperty
    pattern = r'\[KeyProperty\((\d+)u,\s*typeof\(([^)]+)\),\s*KeyAccessType\.([^)]+)\)\]\s*(\w+)'
    
    commands = []
    for match in re.finditer(pattern, content):
        value = int(match.group(1))
        data_type = match.group(2)
        access_type = match.group(3)
        key_name = match.group(4)
        
        # Parse category from key name
        # DJICameraXxx -> Camera
        # DJIMainControllerXxx -> MainController
        # DJIRobomasterSystemXxx -> RobomasterSystem
        if key_name.startswith("DJI"):
            remainder = key_name[3:]
            # Try to identify the subsystem
            for prefix in ["Camera", "MainController", "Gimbal", "RobomasterSystem", 
                          "Vision", "Perception", "ESCFirmware", "WiFiLink", "SDRLink",
                          "AirLink", "Armor", "WaterGun", "InfraredGun", "Battery",
                          "GamePad", "Claw", "Arm", "RemoteController"]:
                if remainder.startswith(prefix):
                    category = prefix
                    rest = remainder[len(prefix):]
                    break
            else:
                category = "Other"
                rest = remainder
        
        commands.append({
            "key_name": key_name,
            "value": value,
            "hex": f"0x{value:08X}",
            "category": category,
            "subsystem": rest if 'rest' in locals() else remainder,
            "data_type": data_type,
            "access_type": access_type
        })
    
    return commands

def extract_event_types(cs_file: Path):
    """Extract DJIUnityEventType enum."""
    content = cs_file.read_text()
    
    # Find enum entries
    pattern = r'(\w+)\s*=\s*(\d+)'
    events = []
    for match in re.finditer(pattern, content):
        name = match.group(1)
        value = int(match.group(2))
        events.append({"name": name, "value": value})
    
    return events

if __name__ == "__main__":
    base = Path("out/winapp_decompiled/DJI")
    
    keys = extract_keys(base / "DJIKeys.cs")
    events = extract_event_types(base / "DJIUnityEventType.cs")
    
    # Count by category
    categories = {}
    for cmd in keys:
        cat = cmd["category"]
        categories[cat] = categories.get(cat, 0) + 1
    
    output = {
        "source": "Windows RoboMaster app (Assembly-CSharp.dll decompiled with ilspycmd)",
        "total_keys": len(keys),
        "total_events": len(events),
        "categories": categories,
        "event_types": events,
        "commands": keys
    }
    
    out_file = Path("out/winapp_commands.json")
    with open(out_file, 'w') as f:
        json.dump(output, f, indent=2)
    
    print(f"Extracted {len(keys)} commands and {len(events)} event types")
    print(f"Written to {out_file}")
    
    print("\nCommands by category:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")
    
    # Print access type breakdown
    access_types = {}
    for cmd in keys:
        at = cmd["access_type"]
        access_types[at] = access_types.get(at, 0) + 1
    
    print("\nAccess types:")
    for at, count in sorted(access_types.items(), key=lambda x: -x[1]):
        print(f"  {at}: {count}")
