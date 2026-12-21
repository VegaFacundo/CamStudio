using System.Windows;
using CamStudio.Controllers;
using CamStudio.Models;
using CamStudio.Services;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using CamStudio.src.Services.CameraRegistration;

namespace CamStudio;

public partial class MainWindow : Window
{
    private readonly ConnectionModel _model;
    private readonly ConnectionController _connectionController;
    private readonly H264Decoder _decoder;
    private LastConnection? _pendingConnection;

    public MainWindow()
    {
        InitializeComponent();
        if (LastConnection.Load() is { } saved)
        {
            IpTextBox.Text = saved.Host;
            PortTextBox.Text = saved.Port.ToString();
        }
        NativeCameraRegistration.EnsureRegistered();

        FFmpegService.Initialize();

        _model = new ConnectionModel();


        _connectionController =
            new ConnectionController(_model);

        _connectionController.ConnectionChanged +=
            OnConnectionChanged;

        _decoder = new H264Decoder();

        _connectionController.VideoFrameReceived +=
            OnVideoFrameReceived;
    }

    private async void ConnectButton_Click(
    object sender,
    RoutedEventArgs e)
    {
        if (_model.IsConnected)
        {
            _connectionController.Disconnect();
            return;
        }

        string ip = IpTextBox.Text.Trim();

        if (!int.TryParse(
                PortTextBox.Text,
                out int port) || port is < 1 or > 65535)
        {
            StatusText.Text = "🔴 Puerto inválido";
            return;
        }

        StatusText.Text = "🟡 Conectando...";
        ConnectButton.IsEnabled = false;
        _pendingConnection = new LastConnection(ip, port);

        await _connectionController.ConnectAsync(
            ip,
            port
        );

        ConnectButton.IsEnabled = true;
    }

    private void OnConnectionChanged()
    {
        Dispatcher.Invoke(() =>
        {
            if (_model.IsConnected)
            {
                StatusText.Text = "🟢 Conectado";

                ClientText.Text =
                    $"Celular: {_model.ClientAddress}";

                ConnectButton.Content = "Desconectar";
                try
                {
                    bool initialized = Native.Initialize(1280, 720, 30);

                 
                }
                catch (Exception ex)
                {
                    MessageBox.Show(
                        ex.ToString(),
                        "ERROR Native.Initialize"
                    );
                }
            }
            else
            {
                _pendingConnection = null;
                StatusText.Text = "🔴 Desconectado";
                ClientText.Text = "Celular: -";

                ConnectButton.Content = "Conectar";
            }
        });
    }

    private void OnVideoFrameReceived(
            byte[] frame,
            long pts,
            int flags
        )
    {
        _decoder.Decode(
            frame,
            pts,
            flags,
            bgrFrame =>
            {
                Dispatcher.Invoke(() =>
                {
                    ShowFrame(
                        bgrFrame,
                        _decoder.Width,
                        _decoder.Height
                    );
                    if (_pendingConnection is { } connected)
                    {
                        _pendingConnection = null;
                        connected.Save();
                    }
                });

                Native.WriteFrame(bgrFrame);
            }
        );
    }

    private void ShowFrame(
            byte[] bgr,
            int width,
            int height
        )
    {
        int stride = width * 3;

        BitmapSource bitmap =
            BitmapSource.Create(
                width,
                height,
                96,
                96,
                PixelFormats.Bgr24,
                null,
                bgr,
                stride
            );

        VideoPreview.Source = bitmap;
    }
}
