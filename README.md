# ReuzeController
a repository for the renovation of the giant controller made in 2020-2021
- Authors: Degeest Bram, De Smet Xander.
- Orginal build: 2020-2021
- Renovation: 2026

![Front view of the renovated giant controller](Aaron%2014-12-2026/docs/Foto%27s/WhatsApp%20Image%202026-12-14%20at%2010.08.40.jpeg)

## about
The giant controller is (like the name says) a giant controller. It is moddeld after the SNES controller from nintendo. 
It has 10 buttons and is connected to a computer with USB. The Start and Select buttons are sent over bluetooth to the main board first. Originaly the buttons worked with a IR sensor that detects button presses, and the controller used a Nucleo board as it's microcontroller with a bluetooth module attacht. the buttons are made out of 3D printed parts. The rest of the controller is a wooden plate cut in the shape of a controller the sides are lasercut wooden parts that bend for smootness. 

## Renovations

### buttons
We reprinted the buttons because, the pevious printed parts were very badly printed wit rough edges. We remade the buttons in fusion 360. The buttons are now cleaner and smoother this improves the use because the buttons don't have rough edges that scrape the side of the buttons. For the D-pad we remade the button holder and the d-pad. The holder is now correctly printed with the mounds for the IR-sensors printed to the base (this was previously printed apart and glued to the base). The start and slect buttons are still the same as the original.

### electronics: first version (ESP32)
The original controller used a nucleo board with an pcb with a bluetooth model connected to it. Since the code for this project was not documented and we couldn't find it anywhere nor distract it from the board. We decided to get rid of the nucleo and the Bluetooth module and recplate it with a ESP32-C3-DevkitC-02  with build in bluetooth. We did however reuse the pcb for the connections of the IR-sensors. To connect the old pcb that was designed for a nucleobaord, we designed a pcb that holds the esp and connects the corrects I/O and powerpins to the pcb.


<img width="425" height="340" alt="image" src="https://github.com/user-attachments/assets/66f79432-92d4-4dbc-a6c6-75aff029199e" />

The code of this version is in [ReuzeController_V01](ReuzeController_V01) and the pcb design is in [Pcb/Giantcontroller](Pcb/Giantcontroller).

### electronics: current version (14-12-2026)
The current version no longer uses the ESP32. It uses two **Arduino Nano 33 BLE** boards:

| Board | Buttons | Connection |
|---|---|---|
| **Master** | D-pad, A, B, X and Y (8 buttons) | USB to the computer that runs the games |
| **Slave** | Start and Select (2 buttons) | Power only (USB charger or power bank), sends its buttons to the Master over bluetooth |

```
[Slave: Start/Select] --bluetooth--> [Master: 8 buttons] --USB--> [Computer: games]
```

The Master searches for the Slave and reconnects by itself when the connection is lost. It sends the state of all 10 buttons to the computer over the USB serial port, so the controller does not show up as a standard bluetooth gamepad anymore.

Every button is connected between its pin and GND. No resistors are needed, because the internal pull-ups are used.

| Master pin | Button | | Slave pin | Button |
|---|---|---|---|---|
| D2 | Down | | D2 | Start |
| D3 | Left | | D3 | Select |
| D4 | Up | | | |
| D5 | Right | | | |
| D6 | B | | | |
| D7 | A | | | |
| D8 | Y | | | |
| D9 | X | | | |

![Wiring diagram of the Master and the Slave (in Dutch)](Aaron%2014-12-2026/docs/aansluitschema.png)

### software
We added **Mega Arcade**, a Python program with four games made for the giant controller:

- **Sterrenjacht**: fly around and catch the stars as fast as possible
- **Pong**: against the computer or with 2 players
- **Vier op een Rij** (connect four): against the computer or with 2 players
- **Space Invaders**: shoot wave after wave and beat the high score

Each game starts with a card that explains the buttons. The games also work with a keyboard and mouse.

There is also a **controller tester** that shows live which buttons are pressed, how often they were pressed and if the Slave is connected.

![The giant controller with the Mega Arcade menu on a laptop](Aaron%2014-12-2026/docs/Foto%27s/WhatsApp%20Image%202026-12-14%20at%2010.08.40%20%281%29.jpeg)

## How to use
You need Python 3 on the computer. The sketches must already be on both Arduinos.

1. Connect the Master to the computer with USB and plug the Slave into a USB charger or power bank.
2. Open a terminal in the folder `Aaron 14-12-2026` and install the Python package (only the first time):
   ```
   pip install -r spel/requirements.txt
   ```
3. Test all 10 buttons, then close the tester. Otherwise the COM port stays occupied and the game can't find the controller:
   ```
   python spel/controller_tester.py
   ```
4. Start the games:
   ```
   python spel/mega_arcade_kids.py
   ```

To use the ready-made VS Code tasks for building, uploading and starting, open the folder `Aaron 14-12-2026` itself in VS Code.

The [detailed manual](Aaron%2014-12-2026/README.md) (in Dutch) explains how to upload the sketches, adjust the buttons, play each game and solve problems.

## Repository
| Folder | Content |
|---|---|
| [Aaron 14-12-2026](Aaron%2014-12-2026) | **Current version**: Arduino sketches, games, controller tester, wiring diagram and photos |
| [3D_Prints](3D_Prints) | 3D models of the buttons and the D-pad holder |
| [LaserCut](LaserCut) | Drawing of the bendable wooden sides |
| [Pcb/Giantcontroller](Pcb/Giantcontroller) | Pcb design for the ESP32 version |
| [ReuzeController_V01](ReuzeController_V01) | Code of the ESP32 version (previous) |
