from pynput import keyboard, mouse
import time, csv, statistics, math, datetime, socket, uuid, requests, os

key_events = []
mouse_data = []
context_data = {}

key_press_times = {}
last_key_release_time = None
start_time = time.time()
char_count = 0
error_count = 0
session_speeds = []
hold_times = []
flight_times = []
last_key = None
repetition_count = 0

last_move_time = None
last_pos = None
last_click_time = None
dragging = False
last_speed = None
last_direction = None
idle_threshold = 1.0

STOP_KEY = keyboard.Key.f12
stop_flag = False

def distance(p1, p2):
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])

def angle(p1, p2):
    return math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))

def on_press(key):
    global char_count, error_count, last_key, repetition_count
    try:
        k = key.char
        char_count += 1
    except AttributeError:
        k = str(key)
        if k in ['Key.backspace', 'Key.delete']:
            error_count += 1

    press_time = time.time()
    key_press_times[k] = press_time

    flight_time = None
    global last_key_release_time
    if last_key_release_time is not None:
        flight_time = press_time - last_key_release_time
        flight_times.append(flight_time)

    repetition_flag = 0
    if last_key == k:
        repetition_count += 1
        repetition_flag = 1
    last_key = k

    key_events.append({
        "source": "keyboard",
        "event": "press",
        "key": k,
        "timestamp": press_time,
        "hold_time": None,
        "flight_time": flight_time,
        "error_flag": 1 if k in ['Key.backspace', 'Key.delete'] else 0,
        "typing_speed": None,
        "acceleration": None,
        "repetition_flag": repetition_flag,
        "consistency_score": None
    })

def on_release(key):
    global last_key_release_time, stop_flag
    try:
        k = key.char
    except AttributeError:
        k = str(key)

    release_time = time.time()
    hold_time = None
    if k in key_press_times:
        hold_time = release_time - key_press_times[k]
        hold_times.append(hold_time)

        for event in reversed(key_events):
            if event["event"] == "press" and event["key"] == k and event["hold_time"] is None:
                event["hold_time"] = hold_time
                break

    key_events.append({
        "source": "keyboard",
        "event": "release",
        "key": k,
        "timestamp": release_time,
        "hold_time": hold_time,
        "flight_time": None,
        "error_flag": 0,
        "typing_speed": None,
        "acceleration": None,
        "repetition_flag": 0,
        "consistency_score": None
    })

    last_key_release_time = release_time

    if key == STOP_KEY:
        stop_flag = True
        return False

def on_move(x, y):
    global last_move_time, last_pos, dragging, last_speed, last_direction
    current_time = time.time()
    pos = (x, y)

    dt, dist, speed, direction = None, None, None, None
    acceleration, curvature = None, None

    if last_move_time is not None and last_pos is not None:
        dt = current_time - last_move_time
        dist = distance(last_pos, pos)
        speed = dist / dt if dt > 0 else 0
        direction = angle(last_pos, pos)

        if last_speed is not None and dt > 0:
            acceleration = (speed - last_speed) / dt
        if last_direction is not None and dist > 0:
            curvature = abs(direction - last_direction) / dist

        idle_time = current_time - last_move_time if last_move_time else None
    else:
        idle_time = None

    mouse_data.append({
        "source": "mouse",
        "event": "move",
        "x": x,
        "y": y,
        "timestamp": current_time,
        "distance": dist,
        "speed": speed,
        "direction": direction,
        "acceleration": acceleration,
        "curvature": curvature,
        "idle_time": idle_time if idle_time and idle_time > idle_threshold else 0,
        "dragging": dragging
    })

    last_move_time = current_time
    last_pos = pos
    last_speed = speed
    last_direction = direction

def on_click(x, y, button, pressed):
    global last_click_time, dragging
    current_time = time.time()
    click_interval = current_time - last_click_time if last_click_time else None

    if pressed:
        dragging = True
        mouse_data.append({
            "source": "mouse",
            "event": "click_down",
            "x": x,
            "y": y,
            "timestamp": current_time,
            "click_interval": click_interval,
            "button": str(button)
        })
    else:
        dragging = False
        mouse_data.append({
            "source": "mouse",
            "event": "click_up",
            "x": x,
            "y": y,
            "timestamp": current_time,
            "click_interval": click_interval,
            "button": str(button)
        })

    last_click_time = current_time

def on_scroll(x, y, dx, dy):
    current_time = time.time()
    mouse_data.append({
        "source": "mouse",
        "event": "scroll",
        "x": x,
        "y": y,
        "timestamp": current_time,
        "scroll_dx": dx,
        "scroll_dy": dy
    })

def get_context():
    now = datetime.datetime.now()
    hour = now.hour
    day = now.strftime("%A")
    try:
        response = requests.get("https://ipinfo.io").json()
        city = response.get("city", "Unknown")
        region = response.get("region", "Unknown")
        country = response.get("country", "Unknown")
        location = f"{city}, {region}, {country}"
    except:
        location = "Location unavailable"
    mac_num = hex(uuid.getnode()).replace("0x", "").upper()
    mac = ":".join(mac_num[i:i+2] for i in range(0, 12, 2))

    return {
        "timestamp": now,
        "hour": hour,
        "day": day,
        "location": location,
        "mac_address": mac
    }

print("[INFO] Recording session started. Press F12 to stop.")

kb_listener = keyboard.Listener(on_press=on_press, on_release=on_release)
ms_listener = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)

kb_listener.start()
ms_listener.start()

kb_listener.join()
ms_listener.stop()

duration = time.time() - start_time
typing_speed = char_count / duration * 60 if duration > 0 else 0
session_speeds.append(typing_speed)

consistency_score = None
if hold_times and flight_times:
    all_times = hold_times + flight_times
    consistency_score = statistics.pstdev(all_times)

acceleration = None
if len(session_speeds) >= 2:
    acceleration = session_speeds[-1] - session_speeds[0]

for event in key_events:
    if event["event"] == "press":
        event["typing_speed"] = typing_speed
        event["acceleration"] = acceleration
        event["consistency_score"] = consistency_score

context_data = get_context()

all_data = key_events + mouse_data
for row in all_data:
    row.update(context_data)

with open("test_user_1.csv", "w", newline="") as f:
    fieldnames = set()
    for row in all_data:
        fieldnames.update(row.keys())
    writer = csv.DictWriter(f, fieldnames=sorted(list(fieldnames)))
    writer.writeheader()
    writer.writerows(all_data)

print("[INFO] Data saved to test_user_1.csv")