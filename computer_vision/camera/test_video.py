from pathlib import Path
import cv2

VIDEO_PATH = Path("test_videos/chantier.mp4")

def main():
    cap = cv2.VideoCapture(str(VIDEO_PATH))
    if not cap.isOpened():
        print("Erreur : impossible d ouvrir la video.")
        return
    print("Video ouverte avec succes !")
    print("Appuie sur Q pour quitter.")
    while True:
        success, frame = cap.read()
        if not success:
            print("Fin de la video.")
            break
        cv2.imshow("AI Workplace Safety - Video Test", frame)
        if cv2.waitKey(25) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
