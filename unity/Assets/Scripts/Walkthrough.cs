using UnityEngine;

// Auto demo for the live link: alternates good and dim modules like an
// operator would, until the user takes over. In the closed-loop test it only
// saves three screenshots as evidence.
public partial class Station
{
    bool guided = true;
    float nextChange;
    int stage;
    readonly bool[] shot = new bool[3];

    void Evidence(int i)
    {
        if (!verify || shot[i]) return;
        shot[i] = true;
        ScreenCapture.CaptureScreenshot(QaPath("view1" + i + ".png"));
    }

    void Walkthrough()
    {
        var c = current;
        if (c.power > 0 && c.lux > 800) Evidence(0);
        if (c.step == 110) Evidence(1);
        if (c.step == 900) Evidence(2);
        if (verify || !guided || Time.time < nextChange || stop) return;
        if (guard && c.step == 10 && part) { guard = false; nextChange = Time.time + 0.8f; return; }
        if (c.step == 10)
        {
            if (!part) { part = true; dim = !dim; nextChange = Time.time + 1.2f; }
            else if (c.part > 0 && !guard) { Begin(); nextChange = Time.time + 1f; }
        }
        else if (c.step == 100 || c.step == 110)
        {
            // Hold the result on screen, open the guard, then take the module out.
            if (stage == 0) { stage = 1; nextChange = Time.time + 1.5f; }
            else if (stage == 1) { guard = true; stage = 2; nextChange = Time.time + 1f; }
            else { if (c.step == 110) Reject(); else part = false; stage = 0; nextChange = Time.time + 1.5f; }
        }
    }
}
