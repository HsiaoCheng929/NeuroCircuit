#include <SoftwareSerial.h>
SoftwareSerial BTSerial(2,3);
byte modeBT=2;
bool usb=false;
unsigned long last=0, readyBT=0;
void setup(){
  Serial.begin(115200);
  BTSerial.begin(9600);
  pinMode(A0,INPUT);
  pinMode(A3,INPUT);
}
void loop(){
  if(Serial.available()){
    int c=Serial.read();
    if(c=='E') usb=true;
    if(c=='S') usb=false;
  }
  if(BTSerial.available()){
    int b=BTSerial.read();
    if(b>=0 && b<=2){
      modeBT=b;
      readyBT=millis();
    }
  }
  unsigned long now=micros();
  if(now-last<4000UL) return;
  last=now;
  bool bt=modeBT!=2 && millis()-readyBT>=1000UL;
  int emg=(usb || (bt && modeBT==1)) ? analogRead(A3) : 0;
  if(usb) Serial.println(emg);
  if(bt){
    int val=modeBT==0 ? analogRead(A0) : emg;
    BTSerial.write((byte)map(val,0,1023,0,255));
  }
}
