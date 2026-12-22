using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

// Twin > Build Windows demo: makes Assets/Lichttest.unity from the Blender
// model and builds ../LocalDemo/Lichttest.exe. The scene and Assets/Materials
// are made again on every build, so edit Station.cs or unity/station_fbx.py,
// not the scene.
public static class BuildTwin
{
    const string Name = "Lichttest", Model = "Assets/Station/Lichttest.fbx", Materials = "Assets/Materials";

    [MenuItem("Twin/Build scene")]
    public static void BuildScene()
    {
        if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        PlayerSettings.colorSpace = ColorSpace.Linear;
        QualitySettings.SetQualityLevel(QualitySettings.names.Length - 1, true);
        QualitySettings.shadows = ShadowQuality.All;
        QualitySettings.shadowResolution = ShadowResolution.VeryHigh;
        QualitySettings.shadowDistance = 5;
        QualitySettings.shadowCascades = 2;
        QualitySettings.antiAliasing = 4;

        var look = JsonUtility.FromJson<Station.Look>(File.ReadAllText(Model.Replace(".fbx", ".materials.json")));
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(Model));
        model.name = "Station model";
        Finish(model, look);

        var sky = new Material(Shader.Find("Skybox/Panoramic"));
        sky.SetTexture("_MainTex", AssetDatabase.LoadAssetAtPath<Texture2D>("Assets/ThirdParty/PolyHaven/empty_warehouse_01_1k.hdr"));
        sky.SetFloat("_Rotation", 120);   // as the world in station.py
        sky.SetFloat("_Exposure", 0.9f);
        Save(sky, "Sky");
        RenderSettings.skybox = sky;
        RenderSettings.ambientMode = AmbientMode.Skybox;
        RenderSettings.ambientIntensity = 1;
        RenderSettings.defaultReflectionMode = DefaultReflectionMode.Skybox;

        var cam = new GameObject("Camera") { tag = "MainCamera" }.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.643f, 0.659f, 0.678f);   // #A4A8AD, the plain background of the stills
        cam.nearClipPlane = 0.01f;
        cam.farClipPlane = 30;
        cam.allowMSAA = true;
        cam.transform.SetPositionAndRotation(new Vector3(-1.45f, 2.2f, 2.5f), Quaternion.LookRotation(new Vector3(1.43f, -1.05f, -2.52f)));
        // Key, fill and rim as the area lights of station.py, as directional lights here.
        Sun("Key", new Vector3(1.6f, 3.0f, 2.2f), 1.15f, true);
        Sun("Fill", new Vector3(-2.6f, 1.8f, 1.4f), 0.3f, false);
        Sun("Rim", new Vector3(-0.6f, 3.0f, -1.8f), 0.45f, false);
        var probe = new GameObject("Reflections").AddComponent<ReflectionProbe>();
        probe.transform.position = new Vector3(0, 1.2f, 0);
        probe.mode = ReflectionProbeMode.Realtime;
        probe.refreshMode = ReflectionProbeRefreshMode.OnAwake;
        probe.size = new Vector3(4, 3, 4);
        probe.resolution = 256;
        probe.boxProjection = true;

        var glow = new Material(Shader.Find("Legacy Shaders/Particles/Additive"));
        glow.mainTexture = AssetDatabase.GetBuiltinExtraResource<Texture2D>("Default-Particle.psd");
        glow.SetColor("_TintColor", new Color(1f, 0.93f, 0.8f, 0.5f));
        Save(glow, "LedGlow");

        var station = new GameObject(Name).AddComponent<Station>();
        station.glowMaterial = glow;
        station.look = look;
        station.model = model.transform;
        EditorSceneManager.SaveScene(scene, "Assets/" + Name + ".unity");
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene("Assets/" + Name + ".unity", true) };
        AssetDatabase.SaveAssets();
    }

    static void Sun(string name, Vector3 from, float intensity, bool shadows)
    {
        var l = new GameObject(name).AddComponent<Light>();
        l.type = LightType.Directional;
        l.transform.rotation = Quaternion.LookRotation(new Vector3(0, 1, 0) - from);
        l.intensity = intensity;
        l.color = new Color(1f, 0.98f, 0.95f);
        l.shadows = shadows ? LightShadows.Soft : LightShadows.None;
        l.shadowStrength = 0.85f;
        l.shadowBias = 0.01f;
        l.shadowNormalBias = 0.1f;
    }

    static void Save(Material m, string name)
    {
        Directory.CreateDirectory(Materials);
        string path = Materials + "/" + name + ".mat";
        AssetDatabase.DeleteAsset(path);
        AssetDatabase.CreateAsset(m, path);
    }

    // One shared material per Blender material, made from its surface values.
    static void Finish(GameObject model, Station.Look look)
    {
        var made = look.materials.ToDictionary(f => f.name, Make);
        foreach (var r in model.GetComponentsInChildren<Renderer>(true))
        {
            r.sharedMaterials = r.sharedMaterials.Select(m => made.TryGetValue(m.name, out var u) ? u : m).ToArray();
            r.shadowCastingMode = r.sharedMaterial.name == "polycarbonate" || r.sharedMaterial.shader.name.StartsWith("Unlit")
                ? ShadowCastingMode.Off : ShadowCastingMode.On;
            r.reflectionProbeUsage = ReflectionProbeUsage.BlendProbesAndSkybox;
        }
    }

    static Color Gamma(float[] c) => new Color(c[0], c[1], c[2]).gamma;

    static Material Make(Station.Finish f)
    {
        Material m;
        if (f.unlit != null && f.unlit.Length == 3)
            m = new Material(Shader.Find("Unlit/Color")) { color = Gamma(f.unlit) };
        else
        {
            m = new Material(Shader.Find("Standard")) { color = Gamma(f.color) };
            m.SetFloat("_Metallic", f.metal);
            // Clear coat has no Standard equivalent: a coated part is just glossier.
            m.SetFloat("_Glossiness", Mathf.Clamp01(1 - f.rough + 0.35f * f.coat));
            if (f.glass > 0.5f) Transparent(m);
            // Lamps and LEDs: emission on, its colour set at run time per renderer.
            m.EnableKeyword("_EMISSION");
            m.SetColor("_EmissionColor", Color.black);
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
        }
        Save(m, f.name);
        return m;
    }

    static void Transparent(Material m)
    {
        m.SetFloat("_Mode", 3);
        m.SetInt("_SrcBlend", (int)BlendMode.One);
        m.SetInt("_DstBlend", (int)BlendMode.OneMinusSrcAlpha);
        m.SetInt("_ZWrite", 0);
        m.DisableKeyword("_ALPHATEST_ON");
        m.DisableKeyword("_ALPHABLEND_ON");
        m.EnableKeyword("_ALPHAPREMULTIPLY_ON");
        m.renderQueue = (int)RenderQueue.Transparent;
        var c = m.color;
        m.color = new Color(c.r, c.g, c.b, 0.08f);
        m.SetFloat("_Glossiness", 0.95f);
    }

    [MenuItem("Twin/Build Windows demo")]
    public static void Build()
    {
        BuildScene();
        PlayerSettings.productName = Name + " Twin";   // window title
        PlayerSettings.companyName = "Aayush Motwani";
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.defaultScreenWidth = 1280;
        PlayerSettings.defaultScreenHeight = 720;
        PlayerSettings.resizableWindow = true;
        var report = BuildPipeline.BuildPlayer(new[] { "Assets/" + Name + ".unity" }, "../LocalDemo/" + Name + ".exe",
            BuildTarget.StandaloneWindows64, BuildOptions.None);
        Debug.Log("Twin build " + report.summary.result);
        if (report.summary.result != UnityEditor.Build.Reporting.BuildResult.Succeeded) throw new System.Exception("Build failed");
    }
}
