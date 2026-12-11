using Avalonia;
using Avalonia.Media;
using System;

namespace Gx80Installer;

class Program
{
    /// <summary>思源黑体 (Source Han Sans SC), shipped inside the app: the whole window uses it.</summary>
    private const string UiFont = "avares://NOVA-Installer/assets/fonts#Source Han Sans SC";

    // Initialization code. Don't use any Avalonia, third-party APIs or any
    // SynchronizationContext-reliant code before AppMain is called: things aren't initialized
    // yet and stuff might break.
    [STAThread]
    public static void Main(string[] args) => BuildAvaloniaApp()
        .StartWithClassicDesktopLifetime(args);

    // Avalonia configuration, don't remove; also used by visual designer.
    public static AppBuilder BuildAvaloniaApp()
        => AppBuilder.Configure<App>()
            .UsePlatformDetect()
#if DEBUG
            .WithDeveloperTools()
#endif
            .With(new FontManagerOptions
            {
                DefaultFamilyName = UiFont,
                FontFallbacks = new[]
                {
                    new FontFallback { FontFamily = new FontFamily(UiFont) },
                    new FontFallback { FontFamily = new FontFamily("Microsoft YaHei, PingFang SC, Noto Sans CJK SC, sans-serif") },
                },
            })
            .WithInterFont()
            .LogToTrace();
}
