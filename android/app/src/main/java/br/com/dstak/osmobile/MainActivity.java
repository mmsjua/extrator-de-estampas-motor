package br.com.dstak.osmobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.print.PrintAttributes;
import android.print.PrintManager;
import android.content.Context;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Button;
import android.view.View;
import android.view.ViewGroup;
import android.graphics.Color;

public class MainActivity extends Activity {
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private static final int FILE_REQUEST = 501;
    private SharedPreferences prefs;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs=getSharedPreferences("dstak_mobile_test",MODE_PRIVATE);
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(11,21,17));
        LinearLayout actions=new LinearLayout(this);
        Button home=button("Início");
        Button print=button("Imprimir / PDF");
        Button config=button("Servidor");
        actions.addView(home,new LinearLayout.LayoutParams(0,56,1));
        actions.addView(print,new LinearLayout.LayoutParams(0,56,1));
        actions.addView(config,new LinearLayout.LayoutParams(0,56,1));
        root.addView(actions);
        web=new WebView(this);
        root.addView(web,new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,0,1));
        setContentView(root);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(true);
        CookieManager.getInstance().setAcceptCookie(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri=request.getUrl();
                if("https".equalsIgnoreCase(uri.getScheme()) && sameHost(uri))return false;
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if(fileCallback!=null)fileCallback.onReceiveValue(null);
                fileCallback=callback;
                try {startActivityForResult(params.createIntent(),FILE_REQUEST);return true;}
                catch(Exception e){fileCallback=null;callback.onReceiveValue(null);return false;}
            }
        });
        home.setOnClickListener(v->loadHome());
        print.setOnClickListener(v->{
            if(web.getUrl()==null || !web.getUrl().startsWith("https://"))return;
            PrintManager manager=(PrintManager)getSystemService(Context.PRINT_SERVICE);
            manager.print("DSTAK OS",web.createPrintDocumentAdapter("DSTAK OS"),new PrintAttributes.Builder().build());
        });
        config.setOnClickListener(v->configure());
        if(prefs.getString("base","").isEmpty())configure();else loadHome();
    }
    private Button button(String title){
        Button b=new Button(this);b.setText(title);b.setAllCaps(false);
        b.setTextColor(Color.WHITE);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(22,84,49)));
        return b;
    }
    private boolean sameHost(Uri uri){
        String base=prefs.getString("base","");
        return !base.isEmpty() && Uri.parse(base).getHost()!=null && Uri.parse(base).getHost().equalsIgnoreCase(uri.getHost());
    }
    private void loadHome(){
        String base=prefs.getString("base","");
        if(base.isEmpty()){configure();return;}
        web.loadUrl(base+"/mobile");
    }
    private void configure(){
        EditText input=new EditText(this);
        input.setSingleLine(true);
        input.setHint("https://seu-servidor-de-teste");
        input.setText(prefs.getString("base",""));
        new AlertDialog.Builder(this).setTitle("Servidor DSTAK de TESTE")
          .setMessage("Use somente um endereço HTTPS de testes. O app não altera o servidor original.")
          .setView(input).setPositiveButton("Salvar",(dialog,which)->{
              String value=input.getText().toString().trim().replaceAll("/+$","");
              Uri uri=Uri.parse(value);
              if(!"https".equalsIgnoreCase(uri.getScheme())||uri.getHost()==null||uri.getUserInfo()!=null){
                  new AlertDialog.Builder(this).setMessage("Informe um endereço HTTPS válido.").setPositiveButton("OK",null).show();
                  return;
              }
              prefs.edit().putString("base",value).apply();
              CookieManager.getInstance().removeAllCookies(null);
              web.clearHistory();
              loadHome();
          }).setNegativeButton("Cancelar",null).show();
    }
    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
        super.onActivityResult(requestCode,resultCode,data);
        if(requestCode==FILE_REQUEST && fileCallback!=null){
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode,data));
            fileCallback=null;
        }
    }
    @Override public void onBackPressed(){
        if(web.canGoBack())web.goBack();else super.onBackPressed();
    }
}
