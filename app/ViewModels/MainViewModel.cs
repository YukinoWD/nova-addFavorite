using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Avalonia.Media;
using Avalonia.Threading;
using Gx80Installer.Engine;

namespace Gx80Installer.ViewModels;

public enum Mode { Welcome, Working, Screen, Done }

public sealed class FactVM { public string Label { get; init; } = ""; public string Value { get; init; } = ""; }

public sealed class MainViewModel : Observable
{
    private readonly EngineClient _engine = new();
    private readonly StringBuilder _details = new();
    private string? _promptId;
    private string _kind = "";

    // ------------------------------------------------------------ what is on screen
    private Mode _mode = Mode.Welcome;
    public bool IsWelcome => _mode == Mode.Welcome;
    public bool IsWorking => _mode == Mode.Working;
    public bool IsScreen => _mode == Mode.Screen;
    public bool IsDone => _mode == Mode.Done;
    public bool InProgress => _mode is Mode.Working or Mode.Screen;
    private void SetMode(Mode m)
    {
        _mode = m;
        foreach (var n in new[] { nameof(IsWelcome), nameof(IsWorking), nameof(IsScreen), nameof(IsDone), nameof(InProgress), nameof(CanClose) }) Raise(n);
    }

    // ------------------------------------------------------------ the big stages
    public ObservableCollection<PhaseVM> Phases { get; } = new();
    private void SetPhases(IReadOnlyList<string> names, int index)
    {
        if (Phases.Count != names.Count || !Phases.Select(p => p.Name).SequenceEqual(names))
        {
            Phases.Clear();
            for (var i = 0; i < names.Count; i++)
                Phases.Add(new PhaseVM { Index = i, Name = names[i], IsFirst = i == 0, IsLast = i == names.Count - 1 });
        }
        foreach (var p in Phases) p.State = p.Index < index ? 2 : p.Index == index ? 1 : 0;
        Eyebrow = Phases.FirstOrDefault(p => p.State == 1)?.Name.ToUpperInvariant() ?? "";
    }
    private string _eyebrow = "";
    /// <summary>The name of the current stage, shown above the title of every screen.</summary>
    public string Eyebrow { get => _eyebrow; private set { Set(ref _eyebrow, value); Raise(nameof(HasEyebrow)); } }
    public bool HasEyebrow => _eyebrow.Length > 0;

    // ------------------------------------------------------------ what was found on the camera
    public ObservableCollection<FactVM> Facts { get; } = new();
    public bool HasFacts => Facts.Count > 0;

    // ------------------------------------------------------------ working view
    private string _workHeadline = "";
    public string WorkHeadline { get => _workHeadline; private set => Set(ref _workHeadline, value); }
    private string _workBody = "";
    public string WorkBody { get => _workBody; private set => Set(ref _workBody, value); }
    private double _progress;
    public double Progress { get => _progress; private set => Set(ref _progress, value); }
    private bool _indeterminate = true;
    public bool Indeterminate { get => _indeterminate; private set { Set(ref _indeterminate, value); Raise(nameof(ShowPercent)); } }
    public bool ShowPercent => !Indeterminate;
    public string Percent => $"{(int)Progress}%";

    // ------------------------------------------------------------ screen view
    public ObservableCollection<BannerVM> Banners { get; } = new();
    public ObservableCollection<ActionVM> Actions { get; } = new();
    public ObservableCollection<OptionVM> Options { get; } = new();
    private string _headline = "";
    public string Headline { get => _headline; private set => Set(ref _headline, value); }
    private string _body = "";
    public string Body { get => _body; private set { Set(ref _body, value); Raise(nameof(HasBody)); } }
    public bool HasBody => _body.Length > 0;
    public bool HasActions => Actions.Count > 0;
    private string _button = "继续";
    public string Button { get => _button; private set => Set(ref _button, value); }
    private string _secondary = "";
    public string Secondary { get => _secondary; private set { Set(ref _secondary, value); Raise(nameof(HasSecondary)); } }
    public bool HasSecondary => _secondary.Length > 0;
    private string _checkboxLabel = "";
    public string CheckboxLabel { get => _checkboxLabel; private set { Set(ref _checkboxLabel, value); Raise(nameof(HasCheckbox)); } }
    public bool HasCheckbox => _checkboxLabel.Length > 0;
    private bool _checked;
    public bool Checked { get => _checked; set { if (Set(ref _checked, value)) { Raise(nameof(CanPrimary)); PrimaryCommand.Refresh(); } } }
    public bool CanPrimary => (!HasCheckbox || Checked) && (!HasTextInput || _typed.Trim().Length > 0) && (!IsSelect || _selectedChoice >= 0);
    private bool _danger;
    public bool IsDanger { get => _danger; private set { Set(ref _danger, value); Raise(nameof(IsNotDanger)); } }
    public bool IsNotDanger => !_danger;
    private IBrush _iconBrush = Brushes.White;
    public IBrush IconBrush { get => _iconBrush; private set => Set(ref _iconBrush, value); }
    private IBrush _iconBack = Brushes.Transparent;
    public IBrush IconBack { get => _iconBack; private set => Set(ref _iconBack, value); }
    private Geometry? _iconGeometry;
    public Geometry? IconGeometry { get => _iconGeometry; private set => Set(ref _iconGeometry, value); }
    public bool IsFile => _kind == "file";
    public bool IsSelect => _kind == "select";
    public ObservableCollection<string> Choices { get; } = new();
    private int _selectedChoice = -1;
    /// <summary>Nothing is preselected: the user must choose (for example the SD card) before going on.</summary>
    public int SelectedChoice { get => _selectedChoice; set { if (Set(ref _selectedChoice, value)) { Raise(nameof(CanPrimary)); PrimaryCommand.Refresh(); } } }
    public bool HasTextInput => _kind is "text" or "word";
    public bool HasOptions => _kind == "choice";
    public bool ShowButtons => _kind != "file" && _kind != "choice";
    public bool ShowDanger => IsScreen && _lock;
    private string _typed = "";
    public string Typed { get => _typed; set { if (Set(ref _typed, value)) { Raise(nameof(CanPrimary)); PrimaryCommand.Refresh(); } } }

    // ------------------------------------------------------------ result
    private bool _success;
    public bool Success { get => _success; private set { Set(ref _success, value); Raise(nameof(Failed)); Raise(nameof(ResultBack)); Raise(nameof(ResultGeometry)); } }
    public bool Failed => !Success;
    public IBrush ResultBack => new SolidColorBrush(Color.Parse(Success ? "#2FA36B" : "#E5484D"));
    public Geometry ResultGeometry => Icons.Get(Success ? "check" : "alert");
    private string _result = "";
    public string Result { get => _result; private set => Set(ref _result, value); }
    public ObservableCollection<ActionVM> NextSteps { get; } = new();
    public ObservableCollection<ActionVM> HelpLines { get; } = new();
    private string _logPath = "";
    public string LogPath { get => _logPath; private set => Set(ref _logPath, value); }

    // ------------------------------------------------------------ details
    public string Details => _details.ToString();
    public event Action? DetailsChanged;
    private bool _showDetails;
    public bool ShowDetails { get => _showDetails; set => Set(ref _showDetails, value); }

    // ------------------------------------------------------------ window
    /// <summary>Never close the window while the engine is working or the camera is being updated.</summary>
    public bool CanClose => !InProgress || (IsScreen && !_lock);
    private bool _lock;
    /// <summary>Developer aids (demo button, autopilot) are only on with GX80_DEV=1.</summary>
    public bool DevMode { get; } = Environment.GetEnvironmentVariable("GX80_DEV") == "1" || Environment.GetEnvironmentVariable("GX80_AUTOSTART") != null;
    public event Func<string, Task<string?>>? PickFileRequested;
    public event Action? CloseRequested;

    public RelayCommand StartCommand { get; }
    public RelayCommand RemoveCommand { get; }
    public RelayCommand DemoCommand { get; }
    public RelayCommand PrimaryCommand { get; }
    public RelayCommand SecondaryCommand { get; }
    public RelayCommand ChooseFileCommand { get; }
    public RelayCommand NoFileCommand { get; }
    public RelayCommand OpenUrlCommand { get; }
    public RelayCommand PickOptionCommand { get; }
    public RelayCommand CancelCommand { get; }
    public RelayCommand OpenLogCommand { get; }
    public RelayCommand CloseCommand { get; }
    public RelayCommand ToggleDetailsCommand { get; }

    public MainViewModel()
    {
        StartCommand = new RelayCommand(() => Begin(false, "install"));
        RemoveCommand = new RelayCommand(() => Begin(false, "uninstall"));
        DemoCommand = new RelayCommand(() => Begin(true, null));
        PrimaryCommand = new RelayCommand(Primary, () => CanPrimary);
        SecondaryCommand = new RelayCommand(Secondary_);
        ChooseFileCommand = new RelayCommand(async () =>
        {
            var path = PickFileRequested == null ? null : await PickFileRequested.Invoke(_hint);
            if (!string.IsNullOrEmpty(path)) Answer(path);
        });
        NoFileCommand = new RelayCommand(() => Answer(""));
        OpenUrlCommand = new RelayCommand(() => { try { Process.Start(new ProcessStartInfo(_url) { UseShellExecute = true }); } catch { } });
        PickOptionCommand = new RelayCommand(o => { if (o is OptionVM v) Answer(v.Index); });
        CancelCommand = new RelayCommand(() => _engine.Cancel());
        OpenLogCommand = new RelayCommand(OpenLog);
        CloseCommand = new RelayCommand(() => CloseRequested?.Invoke());
        ToggleDetailsCommand = new RelayCommand(() => ShowDetails = !ShowDetails);

        Facts.CollectionChanged += (_, _) => Raise(nameof(HasFacts));
        Actions.CollectionChanged += (_, _) => Raise(nameof(HasActions));
        _engine.Message += m => Dispatcher.UIThread.Post(() => Handle(m));
        _engine.Exited += (code, err) => Dispatcher.UIThread.Post(() => OnExited(code, err));
    }

    private bool _demo;
    private string _hint = "";
    private string _url = "";
    public bool HasUrl => _url.Length > 0 && _kind == "file";
    private string _skipLabel = "我没有这个文件";
    /// <summary>Text of the "no file" button on a file screen (the engine sends its own wording: for the NOVA
    /// release the file is optional, for the Panasonic firmware it is not).</summary>
    public string SkipLabel { get => _skipLabel; private set => Set(ref _skipLabel, value); }
    /// <summary>The window title carries the release name and version (the .NET assembly version, set in the csproj).</summary>
    public string Title => "NOVA-WD-Installer v" + version_text();


    /// <summary>1.1 → "1.1", 1.1.2 → "1.1.2" (the csproj writes a trailing .0; drop it so the title matches
    /// the archive name `NOVA-WD-Installer_v1.1-...`).</summary>
    private static string version_text()
    {
        var v = typeof(MainViewModel).Assembly.GetName().Version;
        if (v is null) return "?";
        return v.Build > 0 ? v.ToString(3) : $"{v.Major}.{v.Minor}";
    }

    // ------------------------------------------------------------ start
    private void Begin(bool demo, string? mode)
    {
        try
        {
            _demo = demo;
            ShowWorking("正在启动…", "");
            var road = mode == "uninstall" ? new[] { "连接", "准备存储卡", "卸载", "完成" }
                                           : new[] { "连接", "备份", "更新 1", "更新 2", "完成" };
            SetPhases(road, -1);   // the road ahead, until the engine says otherwise
            _engine.Start(demo, mode: mode);
        }
        catch (Exception e)
        {
            Finish(false, "安装程序引擎无法启动。", Array.Empty<string>(),
                   new[] { "安装程序文件不完整。请重新下载安装程序，并保持整个文件夹在一起。", e.Message }, "");
        }
    }

    // ------------------------------------------------------------ engine events
    private void Handle(EngineMessage m)
    {
        switch (m.Type)
        {
            case "say":
                Log(m.Str("text"));
                var t = m.Str("text").TrimStart();
                if (t.StartsWith("PROBLEM") || t.StartsWith("STOP") || t.StartsWith("ERROR") || t.StartsWith("UNEXPECTED")
                    || t.StartsWith("问题") || t.StartsWith("已停止") || t.StartsWith("错误") || t.StartsWith("意外"))
                    AddBanner(m.Str("text").Trim(), true);
                else if (m.Str("level") == "warn" || t.StartsWith("WARNING") || t.StartsWith("警告"))
                    AddBanner(m.Str("text").Trim(), false);
                break;
            case "raw": Log(m.Str("text")); break;
            case "title": Log(m.Str("text")); break;
            case "box": foreach (var l in m.Lines("lines")) Log(l); break;
            case "step": Log($"=== 步骤 {m.Int("n")}：{m.Str("title")}"); Banners.Clear(); break;
            case "phases":
                SetPhases(m.Lines("names"), m.Int("index"));
                break;
            case "facts":
                Facts.Clear();
                if (m.Json.TryGetProperty("items", out var arr))
                    foreach (var it in arr.EnumerateArray())
                        Facts.Add(new FactVM { Label = it[0].GetString() ?? "", Value = it[1].GetString() ?? "" });
                break;
            case "working": ShowWorking(m.Str("headline"), m.Str("body")); break;
            case "progress":
                long done = m.Long("done"), total = m.Long("total");
                if (total > 0 && IsWorking) { Indeterminate = false; Progress = 100.0 * done / total; Raise(nameof(Percent)); }
                break;
            case "prompt": OnPrompt(m); break;
            case "done": Finish(m.Int("code") == 0, m.Str("result"), m.Lines("next"), m.Lines("help"), m.Str("log")); break;
        }
    }

    private void ShowWorking(string headline, string body)
    {
        _promptId = null; _kind = "";
        WorkHeadline = headline; WorkBody = body;
        Indeterminate = true; Progress = 0; Raise(nameof(Percent));
        SetMode(Mode.Working);
    }

    private void AddBanner(string text, bool problem)
    {
        Banners.Add(new BannerVM(text, problem));
        while (Banners.Count > 3) Banners.RemoveAt(0);
    }

    // ------------------------------------------------------------ questions
    private void OnPrompt(EngineMessage m)
    {
        _promptId = m.Str("id");
        _kind = m.Str("kind");
        _currentKey = "";
        var text = m.Str("text");
        Actions.Clear(); Options.Clear(); Choices.Clear(); SelectedChoice = -1;
        Typed = ""; Checked = false; _hint = m.Str("hint");
        string icon = "info", style = "normal";
        string headline = text, body = "", button = "继续", secondary = "", checkbox = "";

        switch (_kind)
        {
            case "screen":
                _currentKey = m.Str("key");
                headline = m.Str("headline"); body = m.Str("body");
                icon = m.Str("icon", "info"); style = m.Str("style", "normal");
                button = m.Str("button", "继续"); secondary = m.Str("secondary"); checkbox = m.Str("checkbox");
                var n = 1;
                foreach (var a in m.Lines("actions")) Actions.Add(new ActionVM { Number = n++, Text = a });
                break;
            case "select":
                _currentKey = m.Str("key");
                headline = m.Str("headline"); body = m.Str("body");
                icon = m.Str("icon", "info"); button = m.Str("button", "继续"); secondary = m.Str("secondary");
                foreach (var o in m.Lines("options")) Choices.Add(o);
                break;
            case "continue": button = "继续"; secondary = "取消"; break;
            case "yesno": button = "是"; secondary = "否"; break;
            case "wait": button = "已完成，继续"; break;
            case "update": headline = "正在更新"; button = "相机已自行重启"; secondary = "出现了其他情况"; icon = "chip"; style = "danger"; body = text; break;
            case "word": button = "继续"; secondary = "取消"; break;
            case "text": button = "继续"; break;
            case "file":
                // the engine may bring its own wording: the Panasonic firmware (required) or a NOVA release (optional)
                var fh = m.Str("headline");
                var fb = m.Str("body");
                headline = fh.Length > 0 ? fh : "需要 Panasonic 的官方固件文件";
                body = fb.Length > 0 ? fb
                    : (text.StartsWith("(demo)") ? text + " " : "") +
                      $"请从 Panasonic 支持页面下载 {(_hint.Length > 0 ? _hint : "固件文件")}（如果拿到的是 .exe 或 .zip，请先解压），然后在这里选择它。安装程序会校验这是不是官方原版文件。";
                var sk = m.Str("skip");
                SkipLabel = sk.Length > 0 ? sk : "我没有这个文件";
                icon = m.Str("icon", "chip"); _url = m.Str("url");
                break;
            case "choice":
                headline = text; icon = "card";
                var k = 0;
                foreach (var o in m.Lines("options")) Options.Add(new OptionVM { Index = k++, Text = o });
                break;
        }
        Headline = headline; Body = body; Button = button; Secondary = secondary; CheckboxLabel = checkbox;
        IsDanger = style == "danger";
        _lock = m.Bool("lock") || _kind == "update";
        var tint = style switch { "danger" => "#E5484D", "warn" => "#E08A00", _ => "#4F7CFF" };
        IconBrush = new SolidColorBrush(Color.Parse(tint));
        var c = Color.Parse(tint);
        IconBack = new SolidColorBrush(Color.FromArgb(0x26, c.R, c.G, c.B));
        IconGeometry = Icons.Get(icon);
        foreach (var nme in new[] { nameof(HasUrl), nameof(SkipLabel), nameof(IsSelect), nameof(IsFile), nameof(HasTextInput), nameof(HasOptions), nameof(ShowButtons), nameof(CanPrimary), nameof(ShowDanger) }) Raise(nme);
        PrimaryCommand.Refresh();
        Log("? " + headline + (body.Length > 0 ? " " + body : ""));
        SetMode(Mode.Screen);
        AutoPilot(_kind);
    }

    private void Primary()
    {
        switch (_kind)
        {
            case "screen": Answer("primary"); break;
            case "continue": Answer(true); break;
            case "yesno": Answer(true); break;
            case "wait": Answer(""); break;
            case "update": Answer(""); break;
            case "select": if (_selectedChoice >= 0) Answer(_selectedChoice); break;
            case "word": case "text": Answer(_typed.Trim()); break;
        }
    }

    private void Secondary_()
    {
        switch (_kind)
        {
            case "screen": Answer("secondary"); break;
            case "select": Answer("refresh"); break;
            case "continue": Answer(false); break;
            case "yesno": Answer(false); break;
            case "update": Answer("Something else happened"); break;
            case "word": _engine.Cancel(); break;
        }
    }

    private void Answer(object value)
    {
        if (_promptId == null) return;
        var id = _promptId; _promptId = null; _kind = "";
        Log("> " + (value is string s ? (s.Length == 0 ? "(done)" : s) : value));
        Banners.Clear();
        ShowWorking(WorkHeadline == "正在启动…" ? "处理中…" : "请稍候…", "");
        _engine.Reply(id, value);
    }

    /// <summary>Development aid only: GX80_AUTOPILOT=a,b answers every question by itself except screens whose key
    /// starts with one of the listed words (to look at the screens without a camera). Not set in normal use.</summary>
    private void AutoPilot(string kind)
    {
        var pause = Environment.GetEnvironmentVariable("GX80_AUTOPILOT");
        if (pause == null) return;
        var key = ""; 
        var stops = pause.Split(',', StringSplitOptions.RemoveEmptyEntries);
        key = _currentKey;
        if (stops.Any(s => key.StartsWith(s) || kind == s || Headline.StartsWith(s))) return;
        var id = _promptId;
        DispatcherTimer.RunOnce(() =>
        {
            if (_promptId != id) return;
            switch (kind)
            {
                case "screen": Answer("primary"); break;
                case "yesno": case "continue": Answer(true); break;
                case "file": Answer(""); break;
                case "choice": case "select": Answer(0); break;
                case "text": case "word": Answer("1"); break;
                default: Answer(""); break;
            }
        }, TimeSpan.FromMilliseconds(Environment.GetEnvironmentVariable("GX80_AUTOPILOT_MS") is { } ms && int.TryParse(ms, out var v) ? v : 900));
    }
    private string _currentKey = "";

    // ------------------------------------------------------------ end
    private void OnExited(int code, string stderr)
    {
        if (IsDone) return;
        Finish(false, "安装程序引擎意外退出（退出码 " + code + "）。", Array.Empty<string>(),
               string.IsNullOrWhiteSpace(stderr) ? Array.Empty<string>() : new[] { stderr.Trim() }, "");
    }

    private void Finish(bool ok, string result, IEnumerable<string> next, IEnumerable<string> help, string log)
    {
        _promptId = null; _kind = "";
        foreach (var p in Phases) p.State = ok ? 2 : p.State;
        Success = ok; LogPath = log;
        Log("RESULT: " + result);
        Result = ok ? (_demo ? "演示结束，没有做任何更改。" : "全部完成，你的相机已经准备好运行 NOVA。") : result;
        NextSteps.Clear(); HelpLines.Clear();
        var i = 1;
        foreach (var x in next) if (x.Trim().Length > 0) NextSteps.Add(new ActionVM { Number = i++, Text = x });
        foreach (var h in help) if (h.Trim().Length > 0) HelpLines.Add(new ActionVM { Number = 0, Text = h });
        SetMode(Mode.Done);
    }

    // ------------------------------------------------------------ misc
    private void Log(string text)
    {
        _details.AppendLine(text);
        Raise(nameof(Details)); DetailsChanged?.Invoke();
    }

    private void OpenLog()
    {
        try
        {
            var dir = string.IsNullOrEmpty(LogPath) ? null : Path.GetDirectoryName(LogPath);
            if (dir == null || !Directory.Exists(dir)) return;
            if (OperatingSystem.IsWindows()) Process.Start("explorer.exe", dir);
            else if (OperatingSystem.IsMacOS()) Process.Start("open", dir);
            else Process.Start("xdg-open", dir);
        }
        catch { /* nothing to do */ }
    }

    public void ChooseFileDropped(string path) { if (IsFile) Answer(path); }

    public void ShutDown() { _engine.Cancel(); _engine.Dispose(); }
}
