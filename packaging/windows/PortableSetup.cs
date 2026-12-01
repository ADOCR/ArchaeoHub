using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

internal static class PortableSetup
{
    private const string Version = "@@VERSION@@";
    private const string Product = "ArchaeoHub " + Version;
    private const string Prefix = "ArchaeoHub-" + Version + "/";
    private const string Inventory = ".archaeohub-" + Version + "-files";
    private const string Uninstaller = "Desinstalar-ArchaeoHub.exe";
    private const string RegistryKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\ArchaeoHub-" + Version;
    private static readonly byte[] Magic = Encoding.ASCII.GetBytes("AHSETUP1");
    private static readonly string Executable = Assembly.GetExecutingAssembly().Location;
    private static string DefaultFolder { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "ArchaeoHub-" + Version); } }
    private static string Shortcuts { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Product); } }

    [STAThread]
    private static int Main(string[] args)
    {
        AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling", false);
        AppContext.SetSwitch("Switch.System.IO.BlockLongPaths", false);
        if (args.Length == 3 && args[0] == "--check")
        {
            try
            {
                if (args[1] == "install") Install(args[2], false, delegate { });
                else if (args[1] == "remove") Uninstall(args[2], false, delegate { });
                else return 2;
                return 0;
            }
            catch (Exception ex) { File.WriteAllText(Executable + ".check-error.txt", ex.ToString()); return 1; }
        }

        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 3 && args[0] == "--remove")
        {
            try
            {
                var pid = int.Parse(args[2]);
                try { using (var original = Process.GetProcessById(pid)) if (!original.WaitForExit(10000)) throw new IOException("Cierra el desinstalador original e inténtalo de nuevo."); }
                catch (ArgumentException) { }
                ShowWindow(args[1], true);
                return 0;
            }
            catch (Exception ex) { MessageBox.Show(ex.Message, Product, MessageBoxButtons.OK, MessageBoxIcon.Error); return 1; }
        }

        if (Path.GetFileName(Executable).Equals(Uninstaller, StringComparison.OrdinalIgnoreCase))
        {
            var directory = Path.GetDirectoryName(Executable);
            if (MessageBox.Show("¿Quitar " + Product + "? Se conservarán los proyectos y los archivos agregados después de la instalación.", Product,
                                MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 0;
            try
            {
                var helper = Path.Combine(Path.GetTempPath(), "ArchaeoHub-remove-" + Guid.NewGuid().ToString("N") + ".exe");
                File.Copy(Executable, helper);
                Process.Start(new ProcessStartInfo(helper, "--remove " + Quote(directory) + " " + Process.GetCurrentProcess().Id) { UseShellExecute = false });
                return 0;
            }
            catch (Exception ex) { MessageBox.Show(ex.Message, Product, MessageBoxButtons.OK, MessageBoxIcon.Error); return 1; }
        }
        ShowWindow(DefaultFolder, false);
        return 0;
    }

    private static string Quote(string value) { return "\"" + value + "\""; }

    private static void ShowWindow(string folder, bool removing)
    {
        using (var form = new Form())
        {
            form.Text = removing ? "Desinstalar " + Product : "Instalar " + Product;
            form.StartPosition = FormStartPosition.CenterScreen;
            form.AutoScaleMode = AutoScaleMode.Font;
            form.Font = SystemFonts.MessageBoxFont;
            form.ClientSize = new Size(630, 196);
            form.MinimumSize = form.Size;
            var layout = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(16), ColumnCount = 1, RowCount = 5 };
            var title = new Label { Text = form.Text, AutoSize = true, Font = new Font(form.Font.FontFamily, 14, FontStyle.Bold) };
            var note = new Label { Text = removing ? "Se quitarán los archivos registrados por el instalador." : "Elige una carpeta nueva para la aplicación. Guarda tus proyectos en otra ubicación.", AutoSize = true };
            var path = new TextBox { Text = folder, Dock = DockStyle.Fill, ReadOnly = true };
            var browse = new Button { Text = "Elegir…", AutoSize = true, Visible = !removing };
            var pathRow = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true };
            pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            pathRow.Controls.Add(path, 0, 0);
            pathRow.Controls.Add(browse, 1, 0);
            var status = new Label { AutoSize = true, Text = "Listo para continuar." };
            var action = new Button { Text = removing ? "Desinstalar" : "Instalar", AutoSize = true };
            var close = new Button { Text = "Cerrar", AutoSize = true };
            var buttons = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft, AutoSize = true };
            buttons.Controls.Add(close); buttons.Controls.Add(action);
            layout.Controls.Add(title, 0, 0); layout.Controls.Add(note, 0, 1);
            layout.Controls.Add(pathRow, 0, 2); layout.Controls.Add(status, 0, 3); layout.Controls.Add(buttons, 0, 4);
            form.Controls.Add(layout);
            form.AcceptButton = action;
            form.CancelButton = close;
            bool busy = false;
            close.Click += delegate { form.Close(); };
            form.FormClosing += delegate(object sender, FormClosingEventArgs e) { if (busy) e.Cancel = true; };
            browse.Click += delegate
            {
                using (var dialog = new FolderBrowserDialog { Description = "Selecciona la carpeta que contendrá ArchaeoHub " + Version + ".", ShowNewFolderButton = true })
                    if (dialog.ShowDialog(form) == DialogResult.OK) path.Text = Path.Combine(dialog.SelectedPath, "ArchaeoHub-" + Version);
            };
            action.Click += async delegate
            {
                busy = true; action.Enabled = false; close.Enabled = false; browse.Enabled = false;
                var progress = new Progress<string>(message => status.Text = message);
                var report = (IProgress<string>)progress;
                var destination = path.Text;
                try
                {
                    await Task.Run(() => { if (removing) Uninstall(destination, true, report.Report); else Install(destination, true, report.Report); });
                    status.Text = removing ? "Desinstalación completada." : "Instalación completada. Abre ArchaeoHub desde Inicio.";
                }
                catch (Exception ex) { status.Text = "La operación no se completó."; MessageBox.Show(form, ex.Message, Product, MessageBoxButtons.OK, MessageBoxIcon.Error); action.Enabled = true; browse.Enabled = true; }
                finally { busy = false; close.Enabled = true; }
            };
            Application.Run(form);
        }
    }

    private static string SafePath(string root, string relative)
    {
        if (string.IsNullOrEmpty(relative) || relative.IndexOfAny(new[] { ':', '\r', '\n', '\t' }) >= 0) throw new InvalidDataException("Nombre de archivo inválido en el paquete.");
        var segments = relative.Replace('\\', '/').Split('/');
        foreach (var segment in segments)
            if (segment.Length == 0 || segment == "." || segment == ".." || segment.EndsWith(".") || segment.EndsWith(" ") || segment.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                throw new InvalidDataException("Ruta inválida en el paquete.");
        var full = Path.GetFullPath(Path.Combine(root, Path.Combine(segments)));
        if (!full.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Ruta fuera de la carpeta de instalación.");
        return full;
    }

    private static bool IsLinked(string path)
    {
        try { return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0; }
        catch (FileNotFoundException) { return false; }
        catch (DirectoryNotFoundException) { return false; }
    }

    private static void CheckParents(string path)
    {
        for (var current = path; !string.IsNullOrEmpty(current); current = Path.GetDirectoryName(current))
            if (IsLinked(current)) throw new IOException("La carpeta seleccionada contiene un enlace de Windows. Elige una ruta directa.");
    }

    private static string Hash(Stream file)
    {
        using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "");
    }

    private static void Install(string folder, bool register, Action<string> report)
    {
        if (!Environment.Is64BitOperatingSystem || Environment.OSVersion.Version.Build < 22000) throw new PlatformNotSupportedException("Se requiere Windows 11 de 64 bits.");
        var root = Path.GetFullPath(folder).TrimEnd(Path.DirectorySeparatorChar);
        CheckParents(root);
        if (File.Exists(root) || Directory.Exists(root) || IsLinked(root)) throw new IOException("Esa carpeta ya existe. Elige otra ubicación para instalar esta versión.");
        if (register) using (var existing = Registry.CurrentUser.OpenSubKey(RegistryKey))
            if (existing != null) throw new IOException("Esta versión ya está registrada. Desinstálala antes de instalarla en otra ubicación.");
        var staging = Path.Combine(Path.GetDirectoryName(root), ".ah-" + Guid.NewGuid().ToString("N").Substring(0, 12));
        Directory.CreateDirectory(staging);
        var created = new List<string>();
        var hashes = new List<string>();
        try
        {
            using (var file = File.OpenRead(Executable))
            using (var reader = new BinaryReader(file, Encoding.ASCII, true))
            {
                file.Position = file.Length - 56;
                if (Encoding.ASCII.GetString(reader.ReadBytes(8)) != Encoding.ASCII.GetString(Magic)) throw new InvalidDataException("Este archivo no contiene el paquete de instalación.");
                var offset = reader.ReadInt64();
                var length = reader.ReadInt64();
                var expected = BitConverter.ToString(reader.ReadBytes(32)).Replace("-", "");
                if (offset <= 0 || length <= 0 || offset > file.Length - 56 || length != file.Length - 56 - offset) throw new InvalidDataException("Paquete de instalación incompleto.");
                using (var payload = new PayloadStream(file, offset, length))
                {
                    report("Comprobando el paquete…");
                    if (Hash(payload) != expected) throw new InvalidDataException("El paquete no coincide con su suma de comprobación.");
                    payload.Position = 0;
                    using (var zip = new ZipArchive(payload, ZipArchiveMode.Read, true))
                    {
                        int count = 0;
                        foreach (var entry in zip.Entries)
                        {
                            if (!entry.FullName.StartsWith(Prefix, StringComparison.Ordinal)) throw new InvalidDataException("Estructura del paquete incorrecta.");
                            var relative = entry.FullName.Substring(Prefix.Length);
                            var target = SafePath(staging, relative);
                            Directory.CreateDirectory(Path.GetDirectoryName(target));
                            using (var destination = new FileStream(target, FileMode.CreateNew, FileAccess.ReadWrite))
                            {
                                created.Add(target);
                                using (var input = entry.Open()) input.CopyTo(destination);
                                if (destination.Length != entry.Length) throw new InvalidDataException("Un archivo del paquete quedó incompleto.");
                                destination.Position = 0;
                                hashes.Add(Hash(destination) + "\t" + relative);
                            }
                            if (++count % 30 == 0) report("Copiando archivos: " + count + " de " + zip.Entries.Count + "…");
                        }
                    }
                }
                foreach (var required in new[] { "ArchaeoWorkspace.exe", "ArchaeoHub.exe", "Qt6Core.dll", "qt.conf" })
                    if (!File.Exists(Path.Combine(staging, required))) throw new InvalidDataException("Falta " + required + " en el paquete.");
                file.Position = 0;
                var uninstaller = Path.Combine(staging, Uninstaller);
                using (var destination = new FileStream(uninstaller, FileMode.CreateNew, FileAccess.ReadWrite))
                {
                    created.Add(uninstaller);
                    using (var program = new PayloadStream(file, 0, offset)) program.CopyTo(destination);
                    destination.Position = 0;
                    hashes.Add(Hash(destination) + "\t" + Uninstaller);
                }
            }
            var inventory = Path.Combine(staging, Inventory);
            File.WriteAllLines(inventory, hashes, Encoding.UTF8);
            created.Add(inventory);
            Directory.Move(staging, root);
        }
        catch
        {
            foreach (var path in created) try { File.Delete(path); } catch (IOException) { }
            RemoveEmptyFolders(staging, created);
            throw;
        }
        if (register)
        {
            try { Register(root); }
            catch (Exception ex) { throw new IOException("Los archivos se instalaron en " + root + ", pero no se pudieron registrar los accesos directos o la desinstalación. Puedes abrir ArchaeoWorkspace.exe desde esa carpeta.", ex); }
        }
    }

    private static void Register(string root)
    {
        using (var key = Registry.CurrentUser.CreateSubKey(RegistryKey))
        {
            key.SetValue("DisplayName", Product);
            key.SetValue("DisplayVersion", Version);
            key.SetValue("InstallLocation", root);
            key.SetValue("DisplayIcon", Path.Combine(root, "ArchaeoHub.exe"));
            key.SetValue("UninstallString", Quote(Path.Combine(root, Uninstaller)));
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
        Directory.CreateDirectory(Shortcuts);
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
        foreach (var shortcut in new[] { new[] { "ArchaeoHub.lnk", "ArchaeoHub.exe" }, new[] { "ArchaeoHub - Ficha avanzada.lnk", "ArchaeoWorkspace.exe" } })
        {
            dynamic link = shell.CreateShortcut(Path.Combine(Shortcuts, shortcut[0]));
            link.TargetPath = Path.Combine(root, shortcut[1]);
            link.WorkingDirectory = root;
            link.Save();
        }
    }

    private static void Uninstall(string folder, bool register, Action<string> report)
    {
        var root = Path.GetFullPath(folder).TrimEnd(Path.DirectorySeparatorChar);
        CheckParents(root);
        var inventory = Path.Combine(root, Inventory);
        if (!File.Exists(inventory) || IsLinked(inventory)) throw new IOException("No se encontró el inventario de esta instalación.");
        var paths = new List<string>();
        var removable = new List<string>();
        report("Comprobando los archivos instalados…");
        foreach (var row in File.ReadLines(inventory))
        {
            var fields = row.Split('\t');
            if (fields.Length != 2 || fields[0].Length != 64) throw new InvalidDataException("Inventario de instalación inválido.");
            var path = SafePath(root, fields[1]);
            CheckParents(path);
            paths.Add(path);
            if (File.Exists(path)) using (var file = File.OpenRead(path)) if (Hash(file) == fields[0]) removable.Add(path);
        }
        // Un archivo ajeno o modificado se conserva en la carpeta.
        report("Quitando los archivos de la aplicación…");
        foreach (var path in removable) File.Delete(path);
        File.Delete(inventory);
        RemoveEmptyFolders(root, paths);
        if (register)
        {
            using (var key = Registry.CurrentUser.OpenSubKey(RegistryKey))
                if (key == null || !root.Equals(key.GetValue("InstallLocation") as string, StringComparison.OrdinalIgnoreCase)) return;
            Registry.CurrentUser.DeleteSubKeyTree(RegistryKey, false);
            if (Directory.Exists(Shortcuts) && !IsLinked(Shortcuts))
            {
                File.Delete(Path.Combine(Shortcuts, "ArchaeoHub.lnk"));
                File.Delete(Path.Combine(Shortcuts, "ArchaeoHub - Ficha avanzada.lnk"));
                File.Delete(Path.Combine(Shortcuts, "ArchaeoHub - Espacio arqueológico.lnk"));
                File.Delete(Path.Combine(Shortcuts, "ArchaeoHub - Herramientas.lnk"));
                if (Directory.GetFileSystemEntries(Shortcuts).Length == 0) Directory.Delete(Shortcuts);
            }
        }
    }

    private static void RemoveEmptyFolders(string root, List<string> files)
    {
        var folders = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { root };
        foreach (var file in files)
            for (var path = Path.GetDirectoryName(file); path != null && path.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase); path = Path.GetDirectoryName(path))
                folders.Add(path);
        var ordered = new List<string>(folders);
        ordered.Sort((a, b) => b.Length.CompareTo(a.Length));
        foreach (var path in ordered) if (Directory.Exists(path) && !IsLinked(path) && Directory.GetFileSystemEntries(path).Length == 0) Directory.Delete(path);
    }

    private sealed class PayloadStream : Stream
    {
        private readonly Stream source;
        private readonly long offset, length;
        private long position;
        internal PayloadStream(Stream source, long offset, long length) { this.source = source; this.offset = offset; this.length = length; }
        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return true; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return length; } }
        public override long Position { get { return position; } set { Seek(value, SeekOrigin.Begin); } }
        public override long Seek(long value, SeekOrigin origin)
        {
            var next = checked((origin == SeekOrigin.Begin ? 0 : origin == SeekOrigin.End ? length : position) + value);
            if (next < 0 || next > length) throw new IOException("Posición inválida en el paquete.");
            return position = next;
        }
        public override int Read(byte[] buffer, int index, int count)
        {
            source.Position = offset + position;
            int read = source.Read(buffer, index, (int)Math.Min(count, length - position));
            position += read;
            return read;
        }
        public override void Flush() { }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int index, int count) { throw new NotSupportedException(); }
    }
}
