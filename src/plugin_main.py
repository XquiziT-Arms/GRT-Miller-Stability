"""
plugin_main.py - GRT Miller Stability plugin entry point.

Launched by GRT as:   MillerStability.exe --ipcport <port>   (Linux: --ipcfile <path>)

Computes the Miller gyroscopic stability factor (SG) for a bullet/barrel/
atmosphere combination, the same public Miller twist-rule used by the Berger
and JBM twist calculators. Pure-Python + Tkinter so the frozen binary stays
small and avoids the 32-bit framework-DLL problems of other plugins.

Flow:
  1. Connect back to GRT on 127.0.0.1:<port>. If no port/connection, show a
     message and exit (no degraded standalone mode), matching the sibling
     Chrono Importer plugin.
  2. Show a window with bullet + barrel + atmosphere inputs.
  3. Compute SG live; show the rating, the safe twist for SG 1.5, and the
     correction factors.
"""

import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import miller_calc as mc
from grt_ipc import GRTClient, parse_connect_args


PAD = {"padx": 10, "pady": 5}


class MillerApp:
    def __init__(self, root, client):
        self.root = root
        self.client = client

        root.title("GRT Miller Stability")
        root.geometry("460x680")
        root.minsize(440, 600)

        self.status_var = tk.StringVar(value="Connected to GRT")
        ttk.Label(root, textvariable=self.status_var, foreground="#2c7").pack(anchor=
            "w", **PAD)

        # ---- Bullet ----
        bf = ttk.LabelFrame(root, text="Bullet")
        bf.pack(fill="x", **PAD)
        self.weight = self._row(bf, "Weight (gr)", "180")
        self.diameter = self._row(bf, "Diameter (in)", "0.284")
        self.length = self._row(bf, "Length (in)", "1.43")

        hint = ttk.Label(
            bf, foreground="#888", wraplength=400,
            text="If length is unknown, a rough estimate is diameter x 4.2.")
        hint.pack(anchor="w", padx=8, pady=(0, 4))

        # Plastic tip: the tip is much lighter than the core, so counting its
        # full length overstates the bullet's length (and understates SG).
        # Optional tip correction, hidden until the box is ticked.
        self.tip_on = tk.BooleanVar(value=False)
        tiprow = ttk.Frame(bf)
        tiprow.pack(fill="x", padx=8, pady=(0, 2))
        ttk.Checkbutton(tiprow, text="Plastic-tipped bullet",
                        variable=self.tip_on,
                        command=self._toggle_tip).pack(side="left")
        self.tip_fields = ttk.Frame(bf)
        self.tip_length = self._row(self.tip_fields, "Tip length (in)", "0.200")
        self.tip_effect = self._row(self.tip_fields, "Tip effect (%)", "50")
        ttk.Label(self.tip_fields, foreground="#888", wraplength=400,
                  text=("Effect %: 0 = count full length, 100 = ignore the tip "
                        "entirely (like JBM tip compensation). 50% is a middle "
                        "estimate; field results vary by bullet, so verify at distance.")
                  ).pack(anchor="w", padx=8, pady=(0, 2))

        # Bullet sources: the active GRT load, a .grtload file, or a sim export.
        btnrow = ttk.Frame(bf)
        btnrow.pack(anchor="w", padx=8, pady=(0, 4))
        ttk.Button(btnrow, text="Read from GRT",
                   command=self.read_from_grt).pack(side="left")
        ttk.Button(btnrow, text="Load bullet from .grtload...",
                   command=self.load_from_grtload).pack(side="left", padx=(6, 0))
        ttk.Button(btnrow, text="Load velocity from JSON...",
                   command=self.load_velocity_from_json).pack(side="left",
                   padx=(6, 0))
        self.loaded_var = tk.StringVar(value="")
        ttk.Label(bf, textvariable=self.loaded_var, foreground="#246",
                  wraplength=400).pack(anchor="w", padx=8, pady=(0, 4))

        # ---- Barrel & Atmosphere ----
        gf = ttk.LabelFrame(root, text="Barrel & Atmosphere")
        gf.pack(fill="x", **PAD)
        self.twist = self._row(gf, "Barrel twist (1 : N in)", "8.5")
        self.velocity = self._row(gf, "Muzzle velocity (ft/s)", "2887")
        self.temp = self._row(gf, "Air temperature (F)", "59")
        self.altitude = self._row(gf, "Altitude (ft)", "0")

        af = ttk.Label(
            gf, foreground="#888", wraplength=400,
            text="Altitude sets standard pressure (ICAO). Temperature uses the value you enter."
        )
        af.pack(anchor="w", padx=8, pady=(0, 4))

        # ---- Buttons ----
        bfr = ttk.Frame(root)
        bfr.pack(fill="x", **PAD)
        ttk.Button(bfr, text="Calculate Stability",
                   command=self.calculate).pack(side="left")
        ttk.Button(bfr, text="Close", command=self.on_close).pack(side="right")

        # ---- Results ----
        rf = ttk.LabelFrame(root, text="Stability Analysis")
        rf.pack(fill="both", expand=True, **PAD)
        self.sg_var = tk.StringVar(value="—")
        self.rating_var = tk.StringVar(value="Enter values and Calculate.")
        self.detail_var = tk.StringVar(value="")
        self.twist_var = tk.StringVar(value="")

        ttk.Label(rf, text="Stability factor (SG):").pack(anchor="w", padx=8,
                                                          pady=(6, 0))
        self.sg_label = ttk.Label(rf, textvariable=self.sg_var,
                                  font=("TkDefaultFont", 22, "bold"))
        self.sg_label.pack(anchor="w", padx=8)
        self.rating_label = ttk.Label(rf, textvariable=self.rating_var,
                                      font=("TkDefaultFont", 11, "bold"),
                                      wraplength=400)
        self.rating_label.pack(anchor="w", padx=8, pady=(2, 4))
        ttk.Label(rf, textvariable=self.detail_var, wraplength=400,
                  foreground="#444").pack(anchor="w", padx=8)
        ttk.Label(rf, textvariable=self.twist_var, wraplength=400,
                  foreground="#246").pack(anchor="w", padx=8, pady=(6, 8))

        root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _row(self, parent, label, default):
        row = ttk.Frame(parent)
        row.pack(fill="x", padx=8, pady=2)
        ttk.Label(row, text=label, width=22).pack(side="left")
        var = tk.StringVar(value=default)
        ttk.Entry(row, textvariable=var, width=12).pack(side="left")
        return var

    def _f(self, var, name, required=True):
        s = var.get().strip()
        if not s:
            if required:
                raise ValueError("%s is required." % name)
            return None
        try:
            return float(s)
        except ValueError:
            raise ValueError("%s must be a number." % name)

    def read_from_grt(self):
        """Auto-read the load currently open in GRT.

        Get_TabOnTop returns the active tab's metadata, including the path to
        its .grtload file. We read that file (the same parser as the manual
        button). If the tab has unsaved changes, the on-disk file is stale, so
        we warn.
        """
        if not self.client:
            self.loaded_var.set("Not connected to GRT.")
            return
        values = self.client.request("Get_TabOnTop", {})
        if not values:
            self.loaded_var.set(
                "GRT did not return an active load. Open a load in GRT, "
                "then click Read from GRT.")
            return
        path = values.get("file")
        caption = values.get("caption") or "load"
        changed = _as_bool(values.get("changed"))
        if not path:
            self.loaded_var.set(
                "The active GRT load has no saved file yet. Save it in GRT "
                "first, or use Load bullet from .grtload.")
            return
        try:
            info = mc.read_projectile_from_grtload(path)
        except Exception as e:
            self.loaded_var.set("Could not read the GRT load file:\n%s" % e)
            return
        msg = self._apply_loaded(info, source="GRT: %s" % caption)

        # Velocity: a .grtload doesn't store muzzle velocity. Try, in order:
        #   1. the live result of the active tab (Get_TabResults),
        #   2. the detailed chunk stream if the result is chunked,
        #   3. a simulation export (.json) saved next to the .grtload.
        # The user can always type it in or load a JSON by hand.
        vmsg = ""
        tabhandle = values.get("tabhandle")
        if tabhandle is not None:
            try:
                res = self.client.get_tab_results(tabhandle)
                v = mc.velocity_from_tabresults(res) if res else None
                if not v and res and res.get("chunked"):
                    v = self._velocity_via_chunks(res)
            except Exception:
                v = None
            if v:
                self.velocity.set("%.1f" % v)
                self.rating_var.set("Ready - click Calculate.")
                vmsg = "\nVelocity %.0f ft/s (live, from GRT)." % v

        if not vmsg:
            jpath = mc.find_matching_sim_json(path)
            if jpath:
                v = mc.read_velocity_from_sim_json(jpath)
                if v:
                    self.velocity.set("%.1f" % v)
                    self.rating_var.set("Ready - click Calculate.")
                    vmsg = "\nVelocity %.0f ft/s (simulated, from sim export)." % v

        if not vmsg:
            vmsg = "\nNo velocity available; enter it, or use Load velocity from JSON."

        # The bullet and twist come from the saved file, so if the tab has
        # unsaved changes they may be out of date. GRT may send "changed" as
        # a real bool or as a string, hence _as_bool.
        #
        if changed:
            self.loaded_var.set(
                msg + vmsg + "\nNote: load has unsaved changes in GRT; "
                "bullet/twist reflect the last save.")
        else:
            self.loaded_var.set(msg + vmsg)

    def _velocity_via_chunks(self, res):
        """Backup: read muzzle velocity from the detailed chunk stream."""
        handle = res.get("chunkStreamHandle")
        count = res.get("chunkCount")
        if handle is None or not count:
            return None
        chunks = []
        try:
            # Muzzle velocity is in the last chunk(s); read only the tail
            # rather than the whole stream.
            start = max(0, int(count) - 2)
            for idx in range(start, int(count)):
                ck = self.client.get_chunk(handle, idx)
                if ck and isinstance(ck.get("data"), list):
                    chunks.append(ck["data"])
        finally:
            try:
                self.client.close_chunkstream(handle)
            except Exception:
                pass
        return mc.velocity_from_chunks(chunks)

    def load_velocity_from_json(self):
        path = filedialog.askopenfilename(
            title="Select a GRT simulation-export .json",
            filetypes=[("GRT sim export", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        v = mc.read_velocity_from_sim_json(path)
        if not v:
            messagebox.showwarning(
                "No velocity found",
                "That file doesn't look like a GRT simulation export with a "
                "ladder/MuzzleVelocity.")
            return
        self.velocity.set("%.1f" % v)
        self.loaded_var.set("Velocity %.0f ft/s from sim export (selected charge)."
                            % v)

    def load_from_grtload(self):
        path = filedialog.askopenfilename(
            title="Select a .grtload file",
            filetypes=[("GRT load files", "*.grtload"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            info = mc.read_projectile_from_grtload(path)
        except Exception as e:
            messagebox.showwarning("Could not read file",
                                   "Failed to read that .grtload:\n\n%s" % e)
            return
        msg = self._apply_loaded(info, source=info.get("name") or "file")
        if "No bullet data" not in msg:
            self.loaded_var.set(
                msg + "\nEnter MUZZLE VELOCITY (a .grtload doesn't store it), "
                "or use Load velocity from JSON.")

    def _apply_loaded(self, info, source):
        """Fill fields from a parsed .grtload; clear what the file lacks.

        Returns the status string (also set into loaded_var).
        """
        filled = []
        if info.get("diameter_in"):
            self.diameter.set("%.4f" % info["diameter_in"])
            filled.append("diameter")
        if info.get("weight_gr"):
            self.weight.set("%.1f" % info["weight_gr"])
            filled.append("weight")
        if info.get("length_in"):
            self.length.set("%.3f" % info["length_in"])
            filled.append("length")
        if info.get("twist_in"):
            self.twist.set("%.2f" % info["twist_in"])
            filled.append("twist")

        if not filled:
            msg = "No bullet data found in that load."
            self.loaded_var.set(msg)
            return msg

        # A .grtload has no muzzle velocity, so clear the old one rather than
        # silently computing with a velocity from a different load.
        self.velocity.set("")
        # Reset results.
        self.sg_var.set("—")
        self.rating_var.set("Enter muzzle velocity, then Calculate.")
        self.rating_label.configure(foreground="#000")
        self.detail_var.set("")
        self.twist_var.set("")

        msg = "Loaded %s from %s." % (", ".join(filled), source)
        self.loaded_var.set(msg)
        return msg

    def calculate(self):
        try:
            self._calculate_impl()
        except Exception:
            import traceback
            tb = traceback.format_exc()
            _log("calculate() failed:\n" + tb)
            messagebox.showwarning(
                "Calculation error",
                "Something went wrong computing stability:\n\n" + tb)

    def _calculate_impl(self):
        try:
            weight = self._f(self.weight, "Weight")
            diameter = self._f(self.diameter, "Diameter")
            length = self._f(self.length, "Length")
            twist = self._f(self.twist, "Barrel twist")
            velocity = self._f(self.velocity, "Muzzle velocity", required=False)
            temp = self._f(self.temp, "Air temperature", required=False)
            altitude = self._f(self.altitude, "Altitude", required=False)
        except ValueError as e:
            messagebox.showwarning("Check inputs", str(e))
            return

        # Plastic-tip correction: shorten the effective length by the chosen
        # share of the tip length.
        tip_on = self.tip_on.get()
        eff_length = length
        tip_len = None
        tip_pct = None
        if tip_on:
            try:
                tip_len = self._f(self.tip_length, "Tip length", required=False)
                tip_pct = self._f(self.tip_effect, "Tip effect", required=False)
            except ValueError as e:
                messagebox.showwarning("Check inputs", str(e))
                return
            if tip_len and tip_pct is not None:
                eff_length = mc.tip_corrected_length(length, tip_len, tip_pct)

        try:
            r = mc.stability_factor(
                weight, diameter, eff_length, twist,
                velocity_fps=velocity, temp_f=temp, altitude_ft=altitude)
            if tip_on and eff_length != length:
                r_raw = mc.stability_factor(
                    weight, diameter, length, twist,
                    velocity_fps=velocity, temp_f=temp, altitude_ft=altitude)
            else:
                r_raw = None
        except ValueError as e:
            messagebox.showwarning("Check inputs", str(e))
            return

        sg = r["sg"]
        rating, note = mc.stability_rating(sg)
        self.sg_var.set("%.2f" % sg)
        self.rating_var.set(rating)
        self.rating_label.configure(foreground=self._rating_color(sg))

        if r_raw is not None:
            # Show the raw (full-length) SG next to the tip-adjusted one.
            pct_disp = int(tip_pct) if tip_pct is not None else 0
            note = ("%s\nTip-adjusted (eff. length %.3f in, %d%% tip effect). "
                    "Raw full-length SG would be %.2f (%s). The true effect is "
                    "bullet-specific - verify stability at distance."
                    % (note, eff_length, pct_disp, r_raw["sg"],
                       mc.stability_rating(r_raw["sg"])[0]))
        self.detail_var.set(note)

        # Slowest twist that still gives SG 1.5 at these conditions.
        try:
            safe_t = mc.required_twist(
                weight, diameter, eff_length, target_sg=1.5,
                velocity_fps=velocity, temp_f=temp, altitude_ft=altitude)
            self.twist_var.set(
                "Slowest twist for SG 1.5 at these conditions: 1:%.1f in"
                % safe_t)
        except ValueError:
            self.twist_var.set("")

    def _toggle_tip(self):
        if self.tip_on.get():
            self.tip_fields.pack(fill="x", padx=0, pady=0)
            self.root.geometry("460x820")
        else:
            self.tip_fields.pack_forget()
            self.root.geometry("460x680")

    @staticmethod
    def _rating_color(sg):
        if sg < 1.0:
            return "#c0392b"
        if sg < 1.4:
            return "#d68910"
        if sg < 1.5:
            return "#7d8a00"
        return "#2c7a2c"

    def on_grt_event(self, name, payload):
        # GRT closed the plugin window or dropped the connection: shut down.
        if name in ("Event_WindowClosed", "Event_Disconnected"):
            self.root.after(0, self.on_close)

    def on_close(self):
        try:
            if self.client:
                self.client.close()
        except Exception:
            pass
        self.root.destroy()


def _logfile_path():
    # Next to the .exe when frozen, else next to this file.
    import os
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "miller_debug.log")


def _log(msg):
    try:
        import time
        with open(_logfile_path(), "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _as_bool(val):
    """Interpret a GRT flag that may be a real bool or a string.

    GRT JSON may deliver booleans as actual bools or as the strings "true"/
    "false". The string "false" is truthy in Python, which would wrongly fire
    on saved loads, so normalize explicitly.
    """
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def main():
    address = parse_connect_args(sys.argv)
    if not address:
        _no_grt("This plugin must be launched from GRT or GRTMultiPlatform.")
        return
    try:
        client = GRTClient(address)
        client.connect(timeout=5.0)
    except Exception as e:
        _log("connect FAILED: %r" % e)
        _no_grt("Could not connect to GRT or GRTMultiPlatform.\n\n%s" % e)
        return

    try:
        root = tk.Tk()
        app = MillerApp(root, client)
        client.on_event = app.on_grt_event
        # Give the window a moment to draw, then pull the active load from
        # GRT automatically.
        root.after(300, app.read_from_grt)
        root.mainloop()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        _log("FATAL in GUI:\n" + tb)
        try:
            _no_grt("Miller Stability hit an error on startup:\n\n" + tb)
        except Exception:
            pass


def _no_grt(text):
    try:
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo("GRT Miller Stability", text)
        r.destroy()
    except Exception:
        print(text)


if __name__ == "__main__":
    main()
